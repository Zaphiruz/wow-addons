-- Tuppence: scans the auction house and keeps three markets apart: the Horde
-- house, the Alliance house and the goblin (shared) one. Item tooltips show
-- each market's price, and a searchable window lists every item scanned.
local ADDON = ...

local db, here            -- TuppenceDB, and this game and realm's prices in it
local game = "era"        -- "era" (Classic Era) or "forever"
local debugging = false
local panel, panelCategory, panelError  -- our page in the game's settings window, or why there isn't one
local window              -- the price window, made the first time it is opened
local scanButton, quickButton  -- our buttons on the game's auction window
-- Set further down, called from above.
local refreshWindow, updateButton, onItemInfo, showMinimap, buildMinimap, quickMenu
-- Filled in further down: the player's lists, the window's filters, and
-- every priced item as the window lists it.
local Lists, Filters, Data, Ledger, Shop, Share = {}, {}, {}, {}, {}, {}

local MARKETS = { "H", "A", "S" }
local LABEL = { H = "Horde", A = "Alliance", S = "Shared" }
local COLOR = { H = "|cffff5040", A = "|cff4a9eff", S = "|cffffd100" }
local WORDS = { horde = "H", alliance = "A", shared = "S", neutral = "S", goblin = "S" }
local GREY = "|cff808080"

local GOLD = "|cffe6b422"                 -- Tuppence's own name
local function say(fmt, ...) print(GOLD .. "Tuppence|r: " .. format(fmt, ...)) end
local function dbg(fmt, ...) if debugging then say("|cff999999" .. fmt .. "|r", ...) end end

-- Forever hides some values from addons at restricted moments ("secret
-- values"). They can't be compared or used in sums, so anything that might
-- be one is checked first. Classic Era has no issecretvalue.
local function isSecret(v) return issecretvalue ~= nil and issecretvalue(v) end
local function str(v) if not isSecret(v) and type(v) == "string" and v ~= "" then return v end end
local function num(v) if not isSecret(v) and type(v) == "number" then return v end end

local function commas(n)
  local s = tostring(math.floor(n)):reverse():gsub("(%d%d%d)", "%1,"):reverse()
  return (s:gsub("^,", ""))
end

local function plural(n, one, many) return n == 1 and ("1 " .. one) or (commas(n) .. " " .. many) end

-- A price in copper, written as the game writes money: each number with its
-- coin's picture after it (GetMoneyString, the same in both games, which
-- gives letters instead to a player with the colourblind setting on). If
-- the game can't say, it is "12g 34s 56c" with coloured letters unless bare.
local function coins(copper, bare)
  copper = math.floor(copper + 0.5)
  local worked, text = pcall(GetMoneyString, copper, true)
  if worked and type(text) == "string" and text ~= "" then return text end
  local g, s, c = math.floor(copper / 10000), math.floor(copper / 100) % 100, copper % 100
  local parts = {}
  if g > 0 then parts[#parts + 1] = commas(g) .. (bare and "g" or "|cffffd700g|r") end
  if s > 0 then parts[#parts + 1] = s .. (bare and "s" or "|cffc7c7cfs|r") end
  if c > 0 or #parts == 0 then parts[#parts + 1] = c .. (bare and "c" or "|cffeda55fc|r") end
  return table.concat(parts, " ")
end

local function ago(seconds)
  if seconds < 90 then return "just now" end
  if seconds < 3600 then return format("%d min ago", math.floor(seconds / 60)) end
  if seconds < 86400 then
    local h = math.floor(seconds / 3600)
    return h == 1 and "1 hour ago" or (h .. " hours ago")
  end
  if seconds < 172800 then return "yesterday" end
  return format("%d days ago", math.floor(seconds / 86400))
end

local function isOld(at) return time() - at > db.oldDays * 86400 end

-- When a house was read: in full (at, 0 for never) and, since then, in part
-- by a quick scan (qat).
local function whenScanned(s, now)
  local part = s.qat and ("in part " .. ago(now - s.qat)) or nil
  if s.at <= 0 then return "scanned " .. (part or "never") end
  return "scanned " .. ago(now - s.at) .. (part and (", " .. part) or "")
end

---------------------------------------------------------------------------
-- Items
--
-- A price is kept under the item's number. An item with a random suffix
-- ("of the Bear") is kept under "number:suffix", so each suffix has its own
-- price. The suffix is the seventh field of an item link.
---------------------------------------------------------------------------
local function itemOf(link)
  if type(link) ~= "string" or isSecret(link) then return end
  local id, suffix = link:match("item:(%d+):[^:]*:[^:]*:[^:]*:[^:]*:[^:]*:(%-?%d+)")
  if not id then id = link:match("item:(%d+)") end
  return tonumber(id), tonumber(suffix) or 0
end

local function keyOf(id, suffix)
  if suffix and suffix ~= 0 then return id .. ":" .. suffix end
  return id
end

local function splitKey(key)
  if type(key) == "number" then return key, 0 end
  local id, suffix = tostring(key):match("^(%d+):(%-?%d+)$")
  return tonumber(id) or 0, tonumber(suffix) or 0
end

local function itemString(key)
  local id, suffix = splitKey(key)
  if suffix ~= 0 then return "item:" .. id .. "::::::" .. suffix end
  return "item:" .. id
end

local function itemInfo(what)
  local get = (C_Item and C_Item.GetItemInfo) or GetItemInfo
  if get then return get(what) end
end

-- A shift-click on one of our rows puts its item's link into the chat box
-- being typed in, as one on an item in a bag does. True when it was such a click.
local function linkClick(key)
  if not key or type(IsModifiedClick) ~= "function" or not IsModifiedClick("CHATLINK") then return false end
  local insert = (type(ChatFrameUtil) == "table" and ChatFrameUtil.InsertLink) or ChatEdit_InsertLink
  if type(insert) ~= "function" then return true end
  local _, link = itemInfo(itemString(key))
  if type(link) == "string" then
    insert(link)
  else
    local saved = here.names[key]
    say("the game hasn't loaded %s yet. Try again in a moment.", saved and saved:sub(2) or "that item")
  end
  return true
end

-- Names are saved as the quality's digit followed by the name.
local function named(name, quality)
  quality = num(quality) or 1
  if quality < 0 or quality > 9 then quality = 1 end
  return math.floor(quality) .. name
end

---------------------------------------------------------------------------
-- Saved data
--
-- TuppenceDB.realms["<game>|<realm>"] = {
--   names = { [item] = "<quality digit><name>" },
--   H = { at = <when scanned>, n = <lots seen>, p = { [item] = <copper for one> },
--         q = { [item] = <how many on sale> },
--         t = { [item] = <when a quick scan read it> }, qat = <when one last ran> },
--   A = ..., S = ...,
-- }
-- A market that was never scanned has no entry. A whole scan replaces a
-- market's whole entry. A quick scan changes only the items it read and
-- gives each its own time in t; a market that has only had quick scans has
-- at = 0. Scans before 0.2.0 counted nothing, so theirs has no q. A quick
-- scan also notes in g = { [item] = <when> } each item it looked for that
-- had no price, until the item is found again or the whole house is read,
-- and in w and wq the whole scan's price and count of each item it replaced.
-- A realm also has ledger, the player's own sales and purchases as the mail
-- told of them (see the ledger), and seq, the number of its last row.
-- The lists, the filters in use and the saved sets of filters are for the
-- whole account: see Lists and Filters.
--
-- For programs that read the saved file (tools/tuppence_export.py), and
-- used by nothing in the game:
--   TuppenceDB.addon = "<this addon's version>"
--   TuppenceDB.kinds["era" or "forever"] = {
--     i = { [item number] = <class * 1000 + sub-class> },   the game's category
--     c = { [class] = "<its name>" }, s = { [class * 1000 + sub-class] = "<its name>" },
--   }
---------------------------------------------------------------------------
local function tidy()
  db.v = 2
  local worked, version = pcall((C_AddOns and C_AddOns.GetAddOnMetadata) or GetAddOnMetadata, ADDON, "Version")
  db.addon = worked and str(version) or nil
  if type(db.kinds) ~= "table" then db.kinds = {} end
  for name, k in pairs(db.kinds) do
    if (name ~= "era" and name ~= "forever") or type(k) ~= "table" or type(k.i) ~= "table"
       or type(k.c) ~= "table" or type(k.s) ~= "table" then
      db.kinds[name] = nil
    else
      for id, code in pairs(k.i) do
        if type(id) ~= "number" or type(code) ~= "number" then k.i[id] = nil end
      end
      for _, names in ipairs({ k.c, k.s }) do
        for code, text in pairs(names) do
          if type(code) ~= "number" or type(text) ~= "string" then names[code] = nil end
        end
      end
    end
  end
  db.debug = db.debug == true
  if db.tip ~= false then db.tip = true end
  db.standIn = db.standIn == true
  if type(db.minimap) ~= "table" then db.minimap = {} end
  if type(db.minimap.hide) ~= "boolean" then db.minimap.hide = false end
  -- Upper left: the other addons' buttons start lower down that side.
  if type(db.minimap.angle) ~= "number" then db.minimap.angle = 150 end
  if type(db.oldDays) ~= "number" or db.oldDays < 1 or db.oldDays > 60 then db.oldDays = 3 end
  db.oldDays = math.floor(db.oldDays)
  if type(db.window) ~= "table" then db.window = {} end
  if type(db.window.sort) ~= "table" then db.window.sort = {} end
  -- Up to 0.1.1 the window had one tick box, for items priced at two houses
  -- or more. That is a filter now.
  if type(db.window.filters) ~= "table" then
    db.window.filters = db.window.both == false and {} or { { k = "num", f = "houses", op = ">=", v = 2 } }
  end
  db.window.both = nil
  db.window.filters = Filters.clean(db.window.filters)
  for _, list in ipairs({ "fav", "watch" }) do
    if type(db[list]) ~= "table" then db[list] = {} end
    for key, on in pairs(db[list]) do
      if on ~= true then db[list][key] = nil end
    end
  end
  local groups, sets = {}, {}
  for _, g in ipairs(type(db.groups) == "table" and db.groups or {}) do
    if type(g) == "table" and type(g.name) == "string" and g.name ~= "" and type(g.items) == "table" then
      groups[#groups + 1] = g
    end
  end
  db.groups = groups
  for _, set in ipairs(type(db.sets) == "table" and db.sets or {}) do
    if type(set) == "table" and type(set.name) == "string" and set.name ~= "" then
      sets[#sets + 1] = { name = set.name, filters = Filters.clean(set.filters) }
    end
  end
  db.sets = sets
  db.shop = Shop.clean(db.shop)
  db.recent = Shop.cleanRecent(db.recent)
  if db.shopTab ~= "recent" then db.shopTab = "lists" end
  if type(db.places) ~= "table" then db.places = {} end
  for key, market in pairs(db.places) do
    if not LABEL[market] then db.places[key] = nil end
  end
  if type(db.seenFaction) ~= "table" then db.seenFaction = {} end
  if type(db.realms) ~= "table" then db.realms = {} end
  for key, r in pairs(db.realms) do
    if type(r) ~= "table" then
      db.realms[key] = nil
    else
      if type(r.names) ~= "table" then r.names = {} end
      local rows, last = {}, 0
      for _, row in ipairs(type(r.ledger) == "table" and r.ledger or {}) do
        if type(row) == "table" and type(row.n) == "number" then
          rows[#rows + 1] = row
          if row.n > last then last = row.n end
        end
      end
      r.ledger = #rows > 0 and rows or nil
      if type(r.seq) ~= "number" or r.seq < last then r.seq = last end
      for _, m in ipairs(MARKETS) do
        local s = r[m]
        if type(s) ~= "table" or type(s.p) ~= "table" or type(s.at) ~= "number" then
          r[m] = nil
        else
          if type(s.n) ~= "number" then s.n = 0 end
          if type(s.q) ~= "table" then s.q = nil end
          if type(s.t) ~= "table" then s.t = nil end
          if type(s.qat) ~= "number" then s.qat = nil end
          if type(s.g) ~= "table" then s.g = nil end
          if type(s.w) ~= "table" then s.w = nil end
          if type(s.wq) ~= "table" then s.wq = nil end
        end
      end
    end
  end
end

---------------------------------------------------------------------------
-- Lists: favourites, the watch list and the player's own groups
--
-- Kept for the whole account: db.fav and db.watch are { [item] = true }, and
-- db.groups is { { name = "Alchemy mats", items = { [item] = true } }, ... }.
-- A list is named "fav", "watch" or "g:" and a group's name.
---------------------------------------------------------------------------
do
  local MOST = 10           -- lines of a watch report before "and N more"

  -- A group by its name, in any case, and where it is in db.groups.
  function Lists.group(name)
    local lower = tostring(name):lower()
    for i, g in ipairs(db.groups) do
      if g.name:lower() == lower then return g, i end
    end
  end

  function Lists.items(list)
    if list == "fav" then return db.fav end
    if list == "watch" then return db.watch end
    local g = type(list) == "string" and list:sub(1, 2) == "g:" and Lists.group(list:sub(3))
    return g and g.items or nil
  end

  function Lists.has(list, key)
    local items = Lists.items(list)
    return items ~= nil and items[key] == true
  end

  function Lists.label(list)
    if list == "fav" then return "Favourites" end
    if list == "watch" then return "Watch list" end
    local g = Lists.group(list:sub(3))
    return g and g.name or list:sub(3)
  end

  -- Puts the item on the list or takes it off. True when it is on it now.
  function Lists.toggle(list, key)
    local items = Lists.items(list)
    if not items then return nil end
    if items[key] then
      items[key] = nil
      return false
    end
    items[key] = true
    return true
  end

  -- Why a name won't do for a group or a saved set of filters, or nil.
  function Lists.badName(name, what)
    if name == "" then return format("a %s needs a name.", what) end
    if #name > 30 then return format("a %s's name can be 30 letters at most.", what) end
    if name:find("[|\"]") then return format("a %s's name can't have quotes or | in it.", what) end
  end

  -- The new group, or nil and why not.
  function Lists.newGroup(name)
    name = strtrim(tostring(name or ""))
    local bad = Lists.badName(name, "group")
    if bad then return nil, bad end
    local there = Lists.group(name)
    if there then return nil, format("there is already a group called %s.", there.name) end
    local g = { name = name, items = {} }
    tinsert(db.groups, g)
    return g
  end

  -- Deletes a group, and the filters in use that pick it.
  function Lists.dropGroup(name)
    local g, i = Lists.group(name)
    if not g then return nil end
    tremove(db.groups, i)
    local list, kept = "g:" .. g.name:lower(), {}
    for _, f in ipairs(db.window.filters) do
      if not (f.k == "list" and f.list:lower() == list) then kept[#kept + 1] = f end
    end
    db.window.filters = kept
    return g
  end

  function Lists.nameOf(key)
    local saved = here.names[key]
    if saved then return saved:sub(2) end
    return str((itemInfo(itemString(key)))) or ("item " .. tostring(key))
  end

  -- After a scan: the watched items whose price at that house changed. old
  -- is the house's prices before the scan (nil for its first), new after.
  -- only is the items a quick scan read: nothing is said of the others,
  -- and nothing at all when none of them is watched. A quiet report (the
  -- shopping page's searches) speaks only when a price did change.
  function Lists.report(market, old, new, only, quiet)
    if not old or next(db.watch) == nil then return end
    local lines, read = {}, 0
    for key in pairs(db.watch) do
      local was, is = old[key], new[key]
      if only and not only[key] then
        was, is = nil, nil
      else
        read = read + 1
      end
      if was ~= is then
        local name = Lists.nameOf(key)
        if was and is then
          lines[#lines + 1] = format("%s: %s to %s (%+d%%)", name, coins(was), coins(is),
                                     math.floor((is - was) / was * 100 + 0.5))
        elseif is then
          lines[#lines + 1] = format("%s: on sale now, at %s", name, coins(is))
        else
          lines[#lines + 1] = format("%s: no longer on sale (it was %s)", name, coins(was))
        end
      end
    end
    if read == 0 then return end
    if #lines == 0 then
      if not quiet then say("watch list: nothing changed at the %s house.", LABEL[market]) end
      return
    end
    table.sort(lines)
    say("watch list, %s: %s changed.", LABEL[market], plural(#lines, "price", "prices"))
    for i = 1, math.min(#lines, MOST) do say("  %s", lines[i]) end
    if #lines > MOST then say("  and %d more.", #lines - MOST) end
  end
end

---------------------------------------------------------------------------
-- Which auction house this is
--
-- The game has no call that says it. A character can only use its own
-- faction's house and the goblin ones, and the goblin ones share one market.
-- In order of trust: what the player said about this place, the faction of
-- the auctioneer being spoken to, the map (Classic Era's numbers), the
-- place's English name, and last "no faction means goblin", which is only
-- believed once the game has been seen to report an auctioneer's faction.
---------------------------------------------------------------------------
local marketHere, lookAround, placeKey, atAuctionHouse, auctionWindow
local shownByEvent = false   -- from the events; used only when the game can't say

do
  local ERA_MAPS = {
    [1454] = "H", [1456] = "H", [1458] = "H",   -- Orgrimmar, Thunder Bluff, Undercity
    [1453] = "A", [1455] = "A", [1457] = "A",   -- Stormwind, Ironforge, Darnassus
    [1434] = "S", [1446] = "S", [1452] = "S",   -- Stranglethorn Vale, Tanaris, Winterspring
  }
  local PLACE_NAMES = {
    ["Orgrimmar"] = "H", ["Thunder Bluff"] = "H", ["Undercity"] = "H",
    ["Stormwind City"] = "A", ["Stormwind"] = "A", ["Ironforge"] = "A", ["Darnassus"] = "A",
    ["Booty Bay"] = "S", ["Gadgetzan"] = "S", ["Everlook"] = "S",
  }
  local FACTIONS = { Horde = "H", Alliance = "A" }

  local function ask(fn, ...)
    if type(fn) ~= "function" then return end
    local ok, a = pcall(fn, ...)
    if ok then return a end
  end

  function auctionWindow()
    if game == "forever" then return AuctionHouseFrame end
    return AuctionFrame
  end

  function atAuctionHouse()
    local pim, kinds = C_PlayerInteractionManager, Enum and Enum.PlayerInteractionType
    if pim and pim.IsInteractingWithNpcOfType and kinds and kinds.Auctioneer then
      local answered, yes = pcall(pim.IsInteractingWithNpcOfType, kinds.Auctioneer)
      if answered and yes == true then return true, "the game says so" end
      if answered and yes == false then
        local frame = auctionWindow()
        if type(frame) == "table" and frame.IsShown and frame:IsShown() == true then return true, "its window is up" end
        return false, "the game says no"
      end
    end
    return shownByEvent, "its events"
  end

  -- What the game reports about where we stand and who we talk to.
  function lookAround()
    local seen = {}
    seen.map = num(ask(C_Map and C_Map.GetBestMapForUnit, "player"))
    seen.zone = str(ask(GetRealZoneText))
    seen.sub = str(ask(GetSubZoneText))
    seen.minimap = str(ask(GetMinimapZoneText))
    seen.hasNpc = ask(UnitExists, "npc") == true
    seen.npc = str(ask(UnitName, "npc"))
    local guid = str(ask(UnitGUID, "npc"))
    seen.npcID = guid and guid:match("^%a+%-%d+%-%d+%-%d+%-%d+%-(%d+)")
    seen.faction = str(ask(UnitFactionGroup, "npc"))
    return seen
  end

  function placeKey(seen)
    seen = seen or lookAround()
    return game .. ":" .. tostring(seen.map or seen.zone or "?")
  end

  -- The market, why, and what was seen.
  function marketHere()
    local seen = lookAround()
    local byFaction = FACTIONS[seen.faction or ""]
    if byFaction then db.seenFaction[game] = true end
    local told = db.places[placeKey(seen)]
    if LABEL[told] then return told, "you said so for this place", seen end
    if byFaction then return byFaction, "the auctioneer is " .. seen.faction, seen end
    local byMap = game == "era" and ERA_MAPS[seen.map or 0]
    if byMap then return byMap, "the map", seen end
    local byName = PLACE_NAMES[seen.sub or ""] or PLACE_NAMES[seen.minimap or ""] or PLACE_NAMES[seen.zone or ""]
    if byName then return byName, "the place's name", seen end
    if seen.hasNpc and db.seenFaction[game] then return "S", "the auctioneer has no faction", seen end
    return nil, "nothing to go by", seen
  end
end

local function tellWhere()
  local market, why, seen = marketHere()
  local open, how = atAuctionHouse()
  dbg("auctioneer %s (npc %s), %s. Map %s, zone %s, area %s.", seen.npc or "?", seen.npcID or "?",
      seen.faction or "no faction", tostring(seen.map or "?"), seen.zone or "?", seen.sub or "?")
  if market then
    dbg("this is the %s auction house: %s.", LABEL[market], why)
  else
    dbg("can't tell which auction house this is: %s.", why)
  end
  dbg("auction window %s (%s). Realm \"%s\", game %s.", open and "open" or "closed", how,
      str(GetRealmName and GetRealmName()) or "", game)
end

---------------------------------------------------------------------------
-- Scanning
--
-- Classic Era: QueryAuctionItems, either the whole house in one go (allowed
-- about once in 15 minutes) or 50 lots to a page, waiting for
-- CanSendAuctionQuery before each. Forever: C_AuctionHouse.SendBrowseQuery
-- with an empty search, which gives one line per item with its lowest
-- price, in batches fetched with RequestMoreBrowseResults.
--
-- A scan is a list of searches. The whole house is one search for
-- everything. A quick scan is one search for each category asked for (the
-- game's own category filter, the same shape in both games) and one for
-- each name on a list: the exact name on Classic Era, and in both games an
-- item with a suffix by the item's own name, which finds every suffix.
--
-- A scan collects into its own tables and changes the market's saved entry
-- only when it finishes, so a scan that is stopped saves nothing. A whole
-- scan replaces the entry. A quick scan changes the items it read: what it
-- found gets its price and its own time, and what it looked for and didn't
-- find is no longer on sale.
--
-- The shopping page searches with quick scans of its own. What it asks for
-- comes in opts:
--   quiet     nothing is said in chat: the page says it
--   progress  called with the scan each time the Scan button is brought up to date
--   done      called with the scan once it has finished and saved
--   stopped   called with why (or nothing) when it is stopped
--   lots      Classic Era: every lot read is kept too, in the scan's list
--   peek      Classic Era: read only this page of each search and save
--             nothing; it is there to put that page in the game's hands
-- and a pick of its own kind, { k = "shop", label =, lines = }, each line
-- an item ({ i = }) or words to search names for ({ w = }).
---------------------------------------------------------------------------
local startScan, stopScan, scanning
local onListUpdate, onBrowseUpdated, onBrowseAdded

do
  local TICK = 0.1          -- seconds between looks at how the scan is doing
  local CHUNK = 2500        -- lots read per tick from a whole-house answer
  local PAGE = 50           -- lots on a page
  local QUIET = 30          -- seconds without an answer before giving up
  local QUIET_ALL = 90      -- the same for a whole-house search, which is slow
  local NAME_MAX = 63       -- letters the game's search box takes
  local NOTHING = {}
  local WHOLE = { { text = "", exact = false } }
  local QUALITY_FILTERS = { "PoorQuality", "CommonQuality", "UncommonQuality", "RareQuality", "EpicQuality",
                            "LegendaryQuality", "ArtifactQuality" }

  local scan                -- the scan in progress, or nil
  local ticking = false

  function scanning() return scan ~= nil end

  local function canScan()
    if game == "forever" then
      return type(C_AuctionHouse) == "table" and type(C_AuctionHouse.SendBrowseQuery) == "function"
    end
    return type(QueryAuctionItems) == "function" and type(CanSendAuctionQuery) == "function"
  end

  local function progress()
    if #scan.searches > 1 then
      return format("%d of %d", scan.at - 1, #scan.searches)
    elseif scan.mode == "pages" and scan.pages and scan.pages > 0 then
      return format("%d%%", math.floor(scan.page / scan.pages * 100))
    elseif scan.mode == "all" and scan.state == "read" and scan.total > 0 then
      return format("%d%%", math.floor((scan.index - 1) / scan.total * 100))
    elseif scan.mode == "browse" and scan.part.count > 0 then
      return commas(scan.part.count)
    end
    return "..."
  end

  function updateButton()
    if quickButton then quickButton:SetEnabled(scan == nil) end
    if not scanButton then return end
    if scan then
      scanButton:SetText("Stop (" .. progress() .. ")")
    else
      local market = marketHere()
      scanButton:SetText("Scan (" .. (market and LABEL[market] or "?") .. ")")
    end
    if scan and scan.opts.progress then scan.opts.progress(scan) end
  end

  function stopScan(why)
    if not scan then return false end
    local s = scan
    if s.quick then dbg("it was on search %d of %d.", s.at, #s.searches) end
    scan = nil
    if s.opts.quiet then
      dbg("a search for the shopping page stopped%s.", why and (": " .. why) or "")
    elseif why then
      say("scan stopped: %s. Nothing was saved.", why)
    else
      say("scan stopped. Nothing was saved.")
    end
    updateButton()
    if s.opts.stopped then s.opts.stopped(why) end
    return true
  end

  local function finishWhole(s)
    local before = here[s.market]
    local items, counted = 0, {}
    for key in pairs(s.prices) do
      items = items + 1
      counted[key] = s.qty[key]
      if s.names[key] then here.names[key] = s.names[key] end
    end
    here[s.market] = { at = time(), n = s.lots, p = s.prices, q = counted }
    say("%s scan done: %s priced, from %s on sale.", LABEL[s.market], plural(items, "item", "items"),
        plural(s.lots, "lot", "lots"))
    dbg("that took %d seconds (%s).", GetTime() - s.started, s.mode or "?")
    Lists.report(s.market, before and before.p, s.prices)
  end

  -- A quick scan changes what it read and nothing else: every item it
  -- looked for, and whatever else its searches turned up.
  local function finishQuick(s)
    local now, entry = time(), here[s.market]
    local first = entry == nil
    if first then
      entry = { at = 0, n = 0, p = {}, q = {} }      -- at = 0: never read in full
      here[s.market] = entry
    end
    entry.q, entry.t, entry.g = entry.q or {}, entry.t or {}, entry.g or {}
    local was, read = {}, {}
    for key in pairs(db.watch) do was[key] = entry.p[key] end
    for key in pairs(s.wanted) do read[key] = true end
    for key in pairs(s.qty) do read[key] = true end
    local onSale, gone = 0, 0
    for key in pairs(read) do
      local price = s.prices[key]
      -- What the whole scan read of this item is kept the first time a
      -- quick scan changes it, so nothing of that scan is lost to the export.
      -- (A price with no time in t is the whole scan's.)
      local whole = entry.t[key] == nil and entry.p[key]
      if whole then
        entry.w, entry.wq = entry.w or {}, entry.wq or {}
        entry.w[key], entry.wq[key] = whole, entry.q[key]
      end
      if price then
        entry.p[key], entry.q[key], entry.t[key], entry.g[key] = price, s.qty[key], now, nil
        if s.names[key] then here.names[key] = s.names[key] end
      else
        -- Looked for and not on sale with a buyout: the export says since when.
        entry.p[key], entry.q[key], entry.t[key], entry.g[key] = nil, nil, nil, now
      end
      if s.wanted[key] then
        if price then onSale = onSale + 1 else gone = gone + 1 end
      end
    end
    entry.qat = now
    if not s.opts.quiet then
      say("%s quick scan done, %s: %s on sale%s.", LABEL[s.market], s.label, plural(onSale, "item", "items"),
          gone > 0 and format(", %d not", gone) or "")
    end
    dbg("that took %d seconds (%s).", GetTime() - s.started, plural(#s.searches, "search", "searches"))
    Lists.report(s.market, not first and was or nil, entry.p, read, s.opts.quiet)
  end

  local function finishScan()
    local s = scan
    scan = nil
    if s.opts.peek then
      updateButton()  -- a look at one page: nothing to save
    else
      if s.quick then finishQuick(s) else finishWhole(s) end
      updateButton()
      Data.changed()
      Data.cats()       -- asks the game for the category of what was priced, which saves it
      if refreshWindow then refreshWindow() end
      Share.scanned(s.market, not s.quick)
    end
    if s.opts.done then s.opts.done(s) end
  end

  -- What one search has found so far. It is put with the rest of the scan
  -- when the search is done. keys is Forever's own key of each item's
  -- cheapest line, and list (only when lots are wanted) every lot read.
  local function newPart(lots)
    return { prices = {}, names = {}, qty = {}, keys = {}, lots = 0, count = 0, list = lots and {} or nil }
  end

  -- The search in hand is done: its finds go into the scan, and the next
  -- search starts, or the scan is finished. An item a later search finds
  -- again takes the later numbers, so nothing is counted twice.
  local function nextSearch(s, now)
    local search, part, found = s.searches[s.at], s.part, 0
    for key, n in pairs(part.qty) do
      found = found + 1
      s.qty[key], s.prices[key] = n, part.prices[key]
      if part.names[key] then s.names[key] = part.names[key] end
      if part.keys[key] then s.keys[key] = part.keys[key] end
      if search.covers then s.wanted[key] = true end
      if search.words then s.byWords[key] = true end
    end
    search.found = found
    for _, lot in ipairs(part.list or NOTHING) do s.list[#s.list + 1] = lot end
    s.lots = s.lots + part.lots
    if s.quick then
      dbg("search %d of %d (%s): %s.", s.at, #s.searches, search.text ~= "" and ('"' .. search.text .. '"') or "a category",
          found == 0 and "nothing on sale" or plural(found, "item", "items"))
    end
    s.at = s.at + 1
    if s.at > #s.searches then return finishScan() end
    s.part = newPart(s.opts.lots)
    s.state, s.sentAt, s.heardAt, s.got, s.asked, s.page, s.pages = "send", now, now, false, false, s.opts.peek or 0, nil
  end

  local function add(part, id, suffix, unit, name, quality)
    local key = keyOf(id, suffix)
    if unit < 1 then unit = 1 end
    local old = part.prices[key]
    if not old or unit < old then part.prices[key] = unit end
    if name and not part.names[key] then part.names[key] = named(name, quality) end
  end

  -- Classic Era ----------------------------------------------------------
  local function readLots(part, first, last, page)
    local me = part.list and str(UnitName("player"))
    for i = first, last do
      local name, _, count, quality, _, _, _, _, _, buyout, _, _, _, owner, _, _, id = GetAuctionItemInfo("list", i)
      if type(id) == "number" then
        if type(count) ~= "number" or count < 1 then count = 1 end
        local _, suffix = itemOf(GetAuctionItemLink("list", i))
        -- Every lot counts towards how many are on sale; only one with a
        -- buyout has a price.
        local key = keyOf(id, suffix or 0)
        part.qty[key] = (part.qty[key] or 0) + count
        local priced = type(buyout) == "number" and buyout > 0
        if priced then
          add(part, id, suffix or 0, math.floor(buyout / count), str(name), quality)
        end
        if part.list then
          part.list[#part.list + 1] = { key = key, count = count, buyout = priced and buyout or nil, page = page,
                                        mine = me ~= nil and owner == me }
        end
      end
    end
  end

  local function stepLegacy(s, now)
    if s.state == "send" then
      local can, canAll = CanSendAuctionQuery()
      if can then
        if not s.mode then
          -- Only the whole house can be had in one go: a quick scan goes by pages.
          s.mode, s.page = (canAll and not s.quick) and "all" or "pages", s.opts.peek or 0
          if not s.quick then
            dbg(canAll and "reading the whole house in one go." or "the whole house isn't allowed yet: going page by page.")
          end
        end
        local search = s.searches[s.at]
        QueryAuctionItems(search.text, nil, nil, s.page, false, -1, s.mode == "all", search.exact, search.filter)
        s.state, s.sentAt, s.got = "wait", now, false
      elseif now - s.sentAt > QUIET then
        stopScan("the auction house stopped answering")
      end
    elseif s.state == "wait" then
      -- An answer counts once the game will take another search: an update
      -- that comes before that is about the search before this one.
      local can = CanSendAuctionQuery()
      if s.got and (can or (s.mode == "all" and now - s.gotAt > 3)) then
        local batch, total = GetNumAuctionItems("list")
        batch, total = num(batch) or 0, num(total) or 0
        if s.mode == "all" then
          s.state, s.index, s.total, s.part.lots = "read", 1, batch, batch
          dbg("the house answered with %d lots (it says %d in all).", batch, total)
        else
          readLots(s.part, 1, batch, s.page)
          s.part.lots, s.pages, s.page = total, math.ceil(total / PAGE), s.page + 1
          if s.page == 1 and not s.quick then
            dbg("first page in: %d lots on it, %d in all, %d pages.", batch, total, s.pages)
          end
          if s.opts.peek or s.page >= s.pages then return nextSearch(s, now) end
          s.state, s.sentAt = "send", now
        end
      elseif now - s.sentAt > (s.mode == "all" and QUIET_ALL or QUIET) then
        stopScan("the auction house stopped answering")
      end
    elseif s.state == "read" then
      local last = math.min(s.total, s.index + CHUNK - 1)
      readLots(s.part, s.index, last)
      s.index = last + 1
      if s.index > s.total then return nextSearch(s, now) end
    end
  end

  function onListUpdate()
    if not scan or scan.state ~= "wait" or game ~= "era" then return end
    if not scan.got then scan.gotAt = GetTime() end
    scan.got = true
  end

  -- Forever --------------------------------------------------------------
  local function ready()
    local isReady = C_AuctionHouse.IsThrottledMessageSystemReady
    if type(isReady) ~= "function" then return true end
    return isReady() == true
  end

  local function browseQuery(search)
    local sorts, filters = {}, {}
    local order, filter = Enum and Enum.AuctionHouseSortOrder, Enum and Enum.AuctionHouseFilter
    if type(order) == "table" then
      for _, name in ipairs({ "Price", "Name" }) do
        if order[name] then sorts[#sorts + 1] = { sortOrder = order[name], reverseSort = false } end
      end
    end
    if type(filter) == "table" then
      for _, name in ipairs(QUALITY_FILTERS) do
        if filter[name] then filters[#filters + 1] = filter[name] end
      end
    end
    return { searchString = search.text, sorts = sorts, filters = filters, itemClassFilters = search.filter }
  end

  local function addResults(part, list)
    if type(list) ~= "table" then return end
    for _, r in ipairs(list) do
      local key, unit = r.itemKey, num(r.minPrice)
      local id = type(key) == "table" and num(key.itemID)
      if id and unit and unit > 0 then
        local name, quality
        local info = C_AuctionHouse.GetItemKeyInfo and C_AuctionHouse.GetItemKeyInfo(key)
        if type(info) == "table" then name, quality = str(info.itemName), info.quality end
        local suffix = num(key.itemSuffix) or 0
        local ours = keyOf(id, suffix)
        if not part.prices[ours] or unit < part.prices[ours] then part.keys[ours] = key end
        add(part, id, suffix, unit, name, quality)
        part.qty[ours] = (part.qty[ours] or 0) + (num(r.totalQuantity) or 0)
        part.lots = part.lots + (num(r.totalQuantity) or 0)
        part.count = part.count + 1
      end
    end
  end

  local function stepModern(s, now)
    if s.state == "send" then
      if ready() then
        s.mode = "browse"
        C_AuctionHouse.SendBrowseQuery(browseQuery(s.searches[s.at]))
        s.state, s.heardAt = "wait", now
      elseif now - s.heardAt > QUIET then
        stopScan("the auction house stopped answering")
      end
      return
    end
    if s.got and C_AuctionHouse.HasFullBrowseResults() then return nextSearch(s, now) end
    if s.asked and now - s.askedAt > 10 then s.asked = false end   -- that one got lost
    if s.got and not s.asked and ready() then
      C_AuctionHouse.RequestMoreBrowseResults()
      s.asked, s.askedAt = true, now
    end
    if now - s.heardAt > QUIET then stopScan("the auction house stopped answering") end
  end

  function onBrowseUpdated()
    if not scan or scan.state ~= "wait" or game ~= "forever" then return end
    scan.part = newPart(scan.opts.lots)   -- the list starts over
    addResults(scan.part, C_AuctionHouse.GetBrowseResults())
    dbg("the browse list arrived: %d items so far.", scan.part.count)
    -- A request for more that is still on its way stays asked for.
    scan.got, scan.heardAt = true, GetTime()
  end

  function onBrowseAdded(added)
    if not scan or scan.state ~= "wait" or game ~= "forever" then return end
    addResults(scan.part, added)
    scan.got, scan.asked, scan.heardAt = true, false, GetTime()
  end

  -- Both -----------------------------------------------------------------
  local function step()
    if not scan then return end
    local s, now = scan, GetTime()
    local worked, err
    if game == "forever" then
      worked, err = pcall(stepModern, s, now)
    else
      worked, err = pcall(stepLegacy, s, now)
    end
    if not worked then
      dbg("the scan broke: %s", tostring(err))
      if scan == s then
        stopScan("something went wrong (switch on /tuppence debug and try again to see what)")
      else   -- it broke while finishing: the prices are saved, what follows a scan may not have happened
        say("something went wrong as the scan finished (switch on /tuppence debug and scan again to see what).")
      end
    end
    if scan then updateButton() end
  end

  local function tick()
    if not scan then ticking = false return end
    step()
    if scan then C_Timer.After(TICK, tick) else ticking = false end
  end

  -- The words to search the auction house for an item with, and whether
  -- they are its whole name. An item with a suffix goes by the item's own
  -- name ("Bandit Buckler"), which finds it under every suffix: whether the
  -- house can be searched for "of the Bear" isn't known. Nil when the game
  -- hasn't given the name yet, or it is longer than a search can be.
  local function searchFor(key)
    local id, suffix = splitKey(key)
    local name
    if suffix == 0 and here.names[key] then
      name = here.names[key]:sub(2)
    else
      name = str((itemInfo(id)))
    end
    if not name or #name > NAME_MAX then return end
    -- Only Classic Era's search can be told to match the whole name.
    return name, suffix == 0 and game == "era"
  end

  -- A quick scan's searches for what was picked (filters for a category or
  -- a list), the items it looks for at this market, its name, how many
  -- items it has to pass over for want of a name, and how many it was given.
  local function plan(market, picks)
    local searches, names, byName, wanted, labels, skipped, given = {}, {}, {}, {}, {}, 0, 0
    local saved = here[market] and here[market].p or NOTHING
    -- A search by name, once however many lines ask for it. One for words
    -- shows everything it finds; one for an item only that item.
    local function byWords(text, exact, words)
      local id = (exact and "=" or "~") .. text:lower()
      if not byName[id] then
        byName[id] = { text = text, exact = exact }
        names[#names + 1] = byName[id]
      end
      if words then byName[id].words = true end
    end
    for _, f in ipairs(picks) do
      labels[#labels + 1] = f.k == "shop" and f.label or Filters.label(f)
      if f.k == "shop" then
        for _, line in ipairs(f.lines) do
          given = given + 1
          if line.i then
            local text, exact = searchFor(line.i)
            if text then
              wanted[line.i] = true
              byWords(text, exact)
            else
              skipped = skipped + 1
            end
          else
            byWords(line.w, false, true)
          end
        end
      elseif f.k == "cat" then
        given = given + 1
        searches[#searches + 1] = { text = "", exact = false, covers = true,
                                    filter = { { classID = f.class, subClassID = f.sub } } }
        for key in pairs(saved) do
          local kind = Data.kind(key)
          if kind and kind.class == f.class and (f.sub == nil or kind.sub == f.sub) then wanted[key] = true end
        end
      else
        for key in pairs(Lists.items(f.list) or NOTHING) do
          given = given + 1
          local text, exact = searchFor(key)
          if text then
            wanted[key] = true
            byWords(text, exact)
          else
            skipped = skipped + 1
          end
        end
      end
    end
    -- The categories as they were given, then the names in a fixed order.
    table.sort(names, function(a, b)
      if a.text ~= b.text then return a.text < b.text end
      return a.exact and not b.exact
    end)
    for _, search in ipairs(names) do searches[#searches + 1] = search end
    return searches, wanted, table.concat(labels, ", "), skipped, given
  end

  -- picks: nothing for the whole house, or what a quick scan is to read.
  -- opts: what the shopping page asks of its searches (see the top of this
  -- section). True once a scan has started; otherwise false, a word for why
  -- not, and the name of what was to be read.
  function startScan(picks, opts)
    opts = opts or NOTHING
    local function no(why, label, fmt, ...)
      if not opts.quiet then say(fmt, ...) end
      return false, why, label
    end
    if scan then return no("busy", nil, "already scanning. /tuppence stop ends it.") end
    if not canScan() then return no("unreadable", nil, "this game's auction house is one Tuppence can't read.") end
    if not atAuctionHouse() then return no("shut", nil, "open an auction house first.") end
    local market = marketHere()
    if not market then
      return no("market", nil, "can't tell which auction house this is. Type /tuppence market horde, alliance or "
                .. "shared, and it will be remembered for this place.")
    end
    local searches, wanted, label, skipped = WHOLE, nil, nil, 0
    if picks then
      local given
      searches, wanted, label, skipped, given = plan(market, picks)
      if given == 0 then
        return no("empty", label, "%s has nothing in it to scan.", label)
      elseif #searches == 0 then
        return no("nameless", label, "none of the items in %s has a name to search the house for. If the game is "
                  .. "still loading them, try again in a moment.", label)
      end
    end
    local now = GetTime()
    scan = { market = market, state = "send", started = now, sentAt = now, heardAt = now, gotAt = now, askedAt = now,
             got = false, asked = false, prices = {}, names = {}, qty = {}, lots = 0, index = 1, total = 0,
             page = opts.peek or 0, searches = searches, at = 1, part = newPart(opts.lots), quick = picks ~= nil,
             wanted = wanted, label = label, opts = opts, keys = {}, byWords = {}, list = {}, skipped = skipped }
    if opts.quiet then
      dbg("a search for the shopping page: %s, %s.", label or "everything", plural(#searches, "search", "searches"))
    elseif picks then
      say("quick scan of the %s auction house: %s. Keep its window open.", LABEL[market], label)
      if skipped == 1 then
        say("1 item skipped: it has no name to search the house for.")
      elseif skipped > 1 then
        say("%d items skipped: they have no names to search the house for.", skipped)
      end
    else
      say("scanning the %s auction house. Keep its window open.", LABEL[market])
    end
    step()
    if scan and not ticking then
      ticking = true
      C_Timer.After(TICK, tick)
    end
    return true
  end
end

-- Our buttons on the game's auction window, made the first time the window
-- is there (the window is loaded when an auctioneer is first spoken to).
local function ensureButton()
  if scanButton then return end
  local parent = auctionWindow()
  if type(parent) ~= "table" then
    dbg("the game's auction window isn't there, so no Scan button. /tuppence scan still works.")
    return
  end
  local made, b = pcall(CreateFrame, "Button", "TuppenceScanButton", parent, "UIPanelButtonTemplate")
  if not made or type(b) ~= "table" then
    dbg("couldn't make the Scan button: %s", tostring(b))
    return
  end
  b:SetSize(130, 22)
  b:SetPoint("BOTTOMRIGHT", parent, "TOPRIGHT", -4, 2)
  b:SetScript("OnClick", function()
    if scanning() then stopScan() else startScan() end
  end)
  b:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_TOP")
    GameTooltip:AddLine("Tuppence")
    GameTooltip:AddLine("Reads every price at this auction house and files it under the house named on the "
                        .. "button. Click again to stop.", 1, 1, 1, true)
    GameTooltip:Show()
  end)
  b:SetScript("OnLeave", function() GameTooltip:Hide() end)
  scanButton = b
  -- Quick scan, to its left: a menu of what to read instead of everything.
  local quick
  made, quick = pcall(CreateFrame, "Button", "TuppenceQuickButton", parent, "UIPanelButtonTemplate")
  if not made or type(quick) ~= "table" then
    dbg("couldn't make the Quick scan button: %s. /tuppence scan watch still works.", tostring(quick))
    return
  end
  quick:SetSize(100, 22)
  quick:SetPoint("RIGHT", b, "LEFT", -4, 0)
  quick:SetText("Quick scan")
  quick:SetScript("OnClick", function(self) quickMenu(self) end)
  quick:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_TOP")
    GameTooltip:AddLine("Tuppence")
    GameTooltip:AddLine("Reads only some prices at this auction house: your watch list, your favourites, a group "
                        .. "or one category. Everything else keeps the price it had.", 1, 1, 1, true)
    GameTooltip:Show()
  end)
  quick:SetScript("OnLeave", function() GameTooltip:Hide() end)
  quickButton = quick
end

---------------------------------------------------------------------------
-- Tooltips
--
-- An item's tooltip gets a line per market that has a price for it, under a
-- blank line and a "Tuppence" heading: the price and how long ago it was
-- read (by that house's whole scan, or by a quick scan since), not how many
-- were on sale (the player asked for the price alone). Each tooltip gets
-- the lines once until it's cleared.
---------------------------------------------------------------------------
local hookTooltips

do
  local doneFor = setmetatable({}, { __mode = "k" })   -- tooltip -> lines already added
  local hooked = setmetatable({}, { __mode = "k" })    -- tooltip -> told to forget when cleared

  local function forget(tip) doneFor[tip] = nil end

  -- id is the item the tooltip says it is about, where the game gives one.
  -- A recipe's tooltip holds the thing it makes as well, and on Forever the
  -- link it hands over is that thing's: a link for another item than id is
  -- left alone, or the recipe gets the price of what it makes.
  local function addPrices(tip, link, id)
    if not (db and here) or not db.tip or doneFor[tip] then return end
    local key, other
    local linkID, suffix = itemOf(link)
    id = num(id)
    if id and linkID and linkID ~= id then other, linkID = linkID, nil end
    if linkID then key = keyOf(linkID, suffix) elseif id then key = id end
    if not key then return end
    doneFor[tip] = true
    if not hooked[tip] and tip.HookScript then
      hooked[tip] = true
      pcall(tip.HookScript, tip, "OnTooltipCleared", forget)
    end
    local now = time()
    local headed = false
    for _, m in ipairs(MARKETS) do
      local s = here[m]
      local p = s and s.p[key]
      if p then
        -- A blank line and our name first, so the lines stand apart from
        -- what other addons have put above them.
        if not headed then
          headed = true
          tip:AddLine(" ")
          tip:AddDoubleLine(GOLD .. "Tuppence|r", GREY .. "lowest buyout each|r")
        end
        local at = (s.t and num(s.t[key])) or s.at
        local age = "(" .. ago(now - at) .. ")"
        if isOld(at) then
          tip:AddDoubleLine(GREY .. LABEL[m] .. "|r", GREY .. coins(p, true) .. "  " .. age .. "|r")
        else
          tip:AddDoubleLine(COLOR[m] .. LABEL[m] .. "|r", coins(p) .. "  " .. GREY .. age .. "|r")
        end
      end
    end
    if debugging then
      tip:AddLine(GREY .. "Tuppence looked up " .. tostring(key) ..
                  (other and (" (the tooltip's link was for " .. other .. ")") or "") .. "|r")
    end
  end

  local function onTooltipData(tip, data)
    if type(tip) ~= "table" or not tip.AddDoubleLine then return end
    local link
    if tip.GetItem then
      local _, l = tip:GetItem()
      link = str(l)
    end
    if type(data) == "table" then
      link = link or str(data.hyperlink)
      addPrices(tip, link, data.id)
    else
      addPrices(tip, link)
    end
  end

  -- A macro on a bar has a tooltip of its own kind, so the call for items
  -- never runs for it. What the macro shows is in the first line of the
  -- tooltip's data: a kind (an item or a spell) and a number. The link, if
  -- the tooltip gives one, has the item's suffix.
  local function onMacroData(tip, data)
    if type(tip) ~= "table" or not tip.AddDoubleLine then return end
    local lines = not isSecret(data) and type(data) == "table" and data.lines
    local line = not isSecret(lines) and type(lines) == "table" and lines[1]
    local kind, id
    if not isSecret(line) and type(line) == "table" then kind, id = line.tooltipType, line.tooltipID end
    if isSecret(kind) or kind ~= Enum.TooltipDataType.Item or not num(id) then
      if debugging then
        local function word(v) return isSecret(v) and "hidden" or v == nil and "none" or tostring(v) end
        tip:AddLine(GREY .. "Tuppence: a macro's tooltip with no item (kind " .. word(kind) .. ", number " .. word(id) .. ")|r")
      end
      return
    end
    local link
    if tip.GetItem then
      local _, l = tip:GetItem()
      link = str(l)
    end
    addPrices(tip, link, id)
  end

  local function onTooltipSetItem(tip)
    local _, link = tip:GetItem()
    addPrices(tip, str(link))
  end

  function hookTooltips()
    local kinds = Enum and Enum.TooltipDataType
    if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and kinds and kinds.Item then
      pcall(TooltipDataProcessor.AddTooltipPostCall, kinds.Item, function(tip, data) pcall(onTooltipData, tip, data) end)
      if kinds.Macro then
        pcall(TooltipDataProcessor.AddTooltipPostCall, kinds.Macro, function(tip, data) pcall(onMacroData, tip, data) end)
      end
    end
    -- Classic Era's tooltips also have a script for it, and Forever's refuse
    -- the hook. Where both run, the second finds the lines already there.
    for _, tip in ipairs({ GameTooltip, ItemRefTooltip }) do
      if type(tip) == "table" and tip.HookScript then
        pcall(tip.HookScript, tip, "OnTooltipSetItem", function(t) pcall(onTooltipSetItem, t) end)
      end
    end
  end
end

---------------------------------------------------------------------------
-- Settings that more than one place changes
---------------------------------------------------------------------------
-- Debug is saved for the account: it stays on over a /reload, so it can show
-- what happens while the addon loads, until it is switched off again.
local function switchDebug(on)
  debugging = on and true or false
  db.debug = debugging
  if panel then panel.debug:SetChecked(debugging) end
  say("debug %s.", debugging and "on" or "off")
  if debugging and panelError then say("the settings page couldn't be made: %s", tostring(panelError)) end
  if debugging and atAuctionHouse() then tellWhere() end
end

local function setOldDays(days, quiet)
  days = tonumber(days)
  if not days or days < 1 or days > 60 or days ~= math.floor(days) then
    if not quiet then say("give a number of days from 1 to 60.") end
    return false
  end
  db.oldDays = days
  if panel then panel.days:SetText(tostring(days)) end
  if not quiet then say("prices older than %s are grey.", plural(days, "day", "days")) end
  if refreshWindow then refreshWindow() end
  return true
end

---------------------------------------------------------------------------
-- Every priced item on this realm, as the window and the filters see it
--
-- Built once and kept until the prices change (Data.changed: a scan
-- finished, or a house was forgotten). A name the game gives later goes
-- onto its item where it stands (Data.named). An item has
-- its prices and quantities by market, its lowest and highest price, the
-- spread between them, and its kind: the game's own category and
-- sub-category, which both games give at once for any item
-- (GetItemInfoInstant). Classic Era's trade goods have no sub-categories
-- like Herb or Cloth; Forever's do.
---------------------------------------------------------------------------
do
  local NOTHING = {}
  local kinds = {}                      -- item number -> { class =, sub = }, or false
  local classNames, subNames = {}, {}   -- as the game named them
  local base, total, unnamed, cats, byKey
  local light                           -- the categories alone, for when the list isn't wanted

  local function asked(name, ...)
    local fn = (C_Item and C_Item[name]) or _G[name]
    if type(fn) ~= "function" then return end
    local worked, text = pcall(fn, ...)
    return worked and str(text) or nil
  end

  -- A category's name as the game gives it, or a sub-category's when sub is
  -- given. Nil when the game has none; it is asked once (false = no answer).
  local function nameOf(class, sub)
    if sub == nil then
      if classNames[class] == nil then classNames[class] = asked("GetItemClassInfo", class) or false end
      return classNames[class] or nil
    end
    subNames[class] = subNames[class] or {}
    if subNames[class][sub] == nil then subNames[class][sub] = asked("GetItemSubClassInfo", class, sub) or false end
    return subNames[class][sub] or nil
  end

  -- Saves an item's category for programs that read the saved file. A name
  -- the game doesn't give leaves the saved one alone.
  local function keep(id, class, sub)
    local saved = db.kinds[game]
    if not saved then
      saved = { i = {}, c = {}, s = {} }
      db.kinds[game] = saved
    end
    local code = class * 1000 + sub
    saved.i[id] = code
    saved.c[class] = nameOf(class) or saved.c[class]
    saved.s[code] = nameOf(class, sub) or saved.s[code]
  end

  local function kindOf(id)
    local k = kinds[id]
    if k == nil then
      k = false
      local instant = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant
      if type(instant) == "function" then
        local worked, _, className, subName, _, _, class, sub = pcall(instant, id)
        class = worked and num(class)
        if class then
          sub = num(sub) or 0
          k = { class = class, sub = sub }
          if not classNames[class] then classNames[class] = str(className) end
          subNames[class] = subNames[class] or {}
          if not subNames[class][sub] then subNames[class][sub] = str(subName) end
          keep(id, class, sub)
        end
      end
      kinds[id] = k
    end
    return k or nil
  end

  -- A category's name, or a sub-category's when sub is given.
  function Data.catName(class, sub)
    if sub == nil then return nameOf(class) or ("Category " .. class) end
    return nameOf(class, sub) or ("Kind " .. class .. "." .. sub)
  end

  function Data.changed()
    base, total, unnamed, cats, byKey, light = nil, nil, nil, nil, nil, nil
    Share.changed()
  end

  -- An item's category and sub-category by its key, or nil.
  function Data.kind(key) return kindOf((splitKey(key))) end

  -- The categories of every priced item, as Data.base gives them, without
  -- making the list: a command or a menu needs no more than this.
  function Data.cats()
    if not light then
      light = {}
      for _, market in ipairs(MARKETS) do
        for key in pairs(here[market] and here[market].p or NOTHING) do
          local kind = kindOf((splitKey(key)))
          if kind then
            light[kind.class] = light[kind.class] or {}
            light[kind.class][kind.sub] = true
          end
        end
      end
    end
    return light
  end

  -- The name saved for an item since the list was made.
  function Data.named(key)
    local rec, saved = base and byKey[key], here.names[key]
    if not rec or type(saved) ~= "string" then return end
    rec.quality, rec.name = tonumber(saved:sub(1, 1)), saved:sub(2)
    rec.lower = rec.name:lower()
  end

  -- The items, how many there are, the ones the saved data has no name for,
  -- and the categories they fall in: { [class] = { [sub] = true } }.
  function Data.base()
    if base then return base, total, unnamed, cats end
    base, total, unnamed, cats, byKey = {}, 0, {}, {}, {}
    for _, market in ipairs(MARKETS) do
      for key in pairs(here[market] and here[market].p or NOTHING) do
        if not byKey[key] then
          total = total + 1
          local id, suffix = splitKey(key)
          local saved, name, quality = here.names[key]
          if saved then
            quality, name = tonumber(saved:sub(1, 1)), saved:sub(2)
          else
            name = "Item " .. tostring(key)
            unnamed[#unnamed + 1] = key
          end
          -- tie puts items that are otherwise equal in order: by item
          -- number, then suffix (a number of its own for each).
          local rec = { key = key, tie = id * 2097152 + suffix + 1048576, name = name, lower = name:lower(),
                        quality = quality, price = {}, qty = {}, n = 0 }
          for _, m in ipairs(MARKETS) do
            local s = here[m]
            local p = s and s.p[key]
            if p then
              rec.price[m] = p
              rec.qty[m] = s.q and num(s.q[key]) or nil
              rec.n = rec.n + 1
              if not rec.low or p < rec.low then rec.low = p end
              if not rec.high or p > rec.high then rec.high = p end
            end
          end
          if rec.n >= 2 then
            rec.spread = rec.high - rec.low
            rec.pct = math.floor(rec.spread / rec.low * 100 + 0.5)
          end
          rec.kind = kindOf(id)
          if rec.kind then
            cats[rec.kind.class] = cats[rec.kind.class] or {}
            cats[rec.kind.class][rec.kind.sub] = true
          end
          base[#base + 1] = rec
          byKey[key] = rec
        end
      end
    end
    return base, total, unnamed, cats
  end
end

---------------------------------------------------------------------------
-- Filters
--
-- The filters in use are db.window.filters, a list of plain records:
--   { k = "cat", class = 7, sub = 9 }        a category, or one of its kinds
--   { k = "list", list = "fav" }             a list: fav, watch or g:<group>
--   { k = "house", m = "H" }                 has a price at that house
--   { k = "name", text = "cloth" }           the name has those letters
--   { k = "num", f = "qty", op = "<", v = 500, at = "any" }
--     f is qty, price, spread (copper), pct (spread in percent), houses or
--     quality; op is <, <=, >, >=, = or range (v to v2); at, for qty and
--     price, is any, H, A, S or sum (qty only: all houses added up).
-- no = true turns any of them round. An item is listed when every filter
-- holds, except that categories, lists and "is this quality" filters are
-- each one "either of these".
---------------------------------------------------------------------------
do
  local QUALITY = { [0] = "Poor", "Common", "Uncommon", "Rare", "Epic", "Legendary" }
  local QUALITY_WORDS = { poor = 0, grey = 0, gray = 0, common = 1, white = 1, uncommon = 2, green = 2, rare = 3,
                          blue = 3, epic = 4, purple = 4, legendary = 5, orange = 5 }
  local FIELDS = { qty = "qty", quantity = "qty", amount = "qty", price = "price", spread = "spread",
                   delta = "spread", houses = "houses", quality = "quality", q = "quality" }
  local FIELD_LABEL = { qty = "Qty", price = "Price", spread = "Spread", pct = "Spread", houses = "Houses",
                        quality = "Quality" }
  local AT_WORDS = { any = "any", horde = "H", alliance = "A", shared = "S", neutral = "S", goblin = "S",
                     all = "sum", total = "sum" }
  local AT_LABEL = { any = "", H = " at Horde", A = " at Alliance", S = " at Shared", sum = " in all" }
  local LIST_WORDS = { fav = "fav", favs = "fav", favourite = "fav", favourites = "fav", favorite = "fav",
                       favorites = "fav", watch = "watch", watched = "watch", watchlist = "watch" }
  local OPS = {
    ["<"] = function(a, b) return a < b end, ["<="] = function(a, b) return a <= b end,
    [">"] = function(a, b) return a > b end, [">="] = function(a, b) return a >= b end,
    ["="] = function(a, b) return a == b end,
  }
  Filters.QUALITY = QUALITY

  -- A saved record made sound, or nil for one that makes no sense.
  local function clean(f)
    if type(f) ~= "table" then return end
    local no = f.no == true or nil
    if f.k == "cat" and type(f.class) == "number" and (f.sub == nil or type(f.sub) == "number") then
      return { k = "cat", class = f.class, sub = f.sub, no = no }
    elseif f.k == "list" and type(f.list) == "string" and (f.list == "fav" or f.list == "watch" or f.list:find("^g:.")) then
      return { k = "list", list = f.list, no = no }
    elseif f.k == "house" and type(f.m) == "string" and LABEL[f.m] then
      return { k = "house", m = f.m, no = no }
    elseif f.k == "name" and type(f.text) == "string" and f.text ~= "" then
      return { k = "name", text = f.text:lower(), no = no }
    elseif f.k == "num" and type(f.f) == "string" and FIELD_LABEL[f.f] and type(f.v) == "number"
           and type(f.op) == "string" and (OPS[f.op] or (f.op == "range" and type(f.v2) == "number")) then
      local at
      if f.f == "qty" or f.f == "price" then
        at = f.at
        if type(at) ~= "string" or not AT_LABEL[at] or (at == "sum" and f.f ~= "qty") then at = "any" end
      end
      return { k = "num", f = f.f, op = f.op, v = f.v, v2 = f.op == "range" and f.v2 or nil, at = at, no = no }
    end
  end

  function Filters.clean(list)
    local sound = {}
    for _, f in ipairs(type(list) == "table" and list or {}) do
      sound[#sound + 1] = clean(f)
    end
    return sound
  end

  -- What a filter tests, whichever way round it is.
  function Filters.id(f)
    if f.k == "cat" then return "cat:" .. f.class .. ":" .. tostring(f.sub) end
    if f.k == "list" then return "list:" .. f.list:lower() end
    if f.k == "house" then return "house:" .. f.m end
    if f.k == "name" then return "name:" .. f.text end
    return table.concat({ "num", f.f, f.at or "", f.op, f.v, f.v2 or "" }, ":")
  end

  local function amount(field, v)
    if field == "price" or field == "spread" then return coins(v, true) end
    if field == "pct" then return tostring(v) .. "%" end
    if field == "quality" then return QUALITY[v] or tostring(v) end
    return commas(v)
  end

  -- A filter as its chip reads.
  function Filters.label(f)
    local text
    if f.k == "cat" then
      text = Data.catName(f.class, f.sub)
    elseif f.k == "list" then
      text = Lists.label(f.list)
    elseif f.k == "house" then
      text = "At " .. LABEL[f.m]
    elseif f.k == "name" then
      text = '"' .. f.text .. '"'
    elseif f.f == "houses" and f.op == ">=" and f.v == 2 then
      text = "Two houses or more"
    elseif f.f == "quality" and f.op == "=" then
      text = amount("quality", f.v)
    elseif f.op == "range" then
      text = format("%s%s %s to %s", FIELD_LABEL[f.f], AT_LABEL[f.at or "any"], amount(f.f, f.v), amount(f.f, f.v2))
    else
      text = format("%s%s %s %s", FIELD_LABEL[f.f], AT_LABEL[f.at or "any"], f.op, amount(f.f, f.v))
    end
    return (f.no and "not " or "") .. text
  end

  local function holds(f, x)
    if x == nil then return false end
    if f.op == "range" then return x >= f.v and x <= f.v2 end
    return OPS[f.op](x, f.v)
  end

  -- Whether a filter picks an item, before its "not".
  local function test(f, rec)
    local k = f.k
    if k == "cat" then
      local kind = rec.kind
      return kind ~= nil and kind.class == f.class and (f.sub == nil or kind.sub == f.sub)
    elseif k == "list" then
      return Lists.has(f.list, rec.key)
    elseif k == "house" then
      return rec.price[f.m] ~= nil
    elseif k == "name" then
      return rec.lower:find(f.text, 1, true) ~= nil
    end
    local field = f.f
    if field == "houses" then return holds(f, rec.n) end
    if field ~= "qty" and field ~= "price" then return holds(f, rec[field]) end
    local values, at = field == "qty" and rec.qty or rec.price, f.at or "any"
    if at == "sum" then
      local sum
      for _, m in ipairs(MARKETS) do
        if values[m] then sum = (sum or 0) + values[m] end
      end
      return holds(f, sum)
    elseif at == "any" then
      for _, m in ipairs(MARKETS) do
        if holds(f, values[m]) then return true end
      end
      return false
    end
    return holds(f, values[at])
  end

  -- A function that says whether an item passes a list of filters.
  function Filters.compile(list)
    local must, never, either = {}, {}, {}
    for _, f in ipairs(list) do
      if f.no then
        never[#never + 1] = f
      else
        local kind = ((f.k == "cat" or f.k == "list") and f.k)
                     or (f.k == "num" and f.f == "quality" and f.op == "=" and "quality") or nil
        if kind then
          either[kind] = either[kind] or {}
          tinsert(either[kind], f)
        else
          must[#must + 1] = f
        end
      end
    end
    return function(rec)
      for i = 1, #never do
        if test(never[i], rec) then return false end
      end
      for i = 1, #must do
        if not test(must[i], rec) then return false end
      end
      for _, group in pairs(either) do
        local hit = false
        for i = 1, #group do
          if test(group[i], rec) then hit = true break end
        end
        if not hit then return false end
      end
      return true
    end
  end

  -- Changing the filters in use --------------------------------------------
  function Filters.add(f)
    f = clean(f)
    if not f then return end
    local id = Filters.id(f)
    for i, g in ipairs(db.window.filters) do
      if Filters.id(g) == id then
        db.window.filters[i] = f      -- the same test again: this one's "not" wins
        return
      end
    end
    tinsert(db.window.filters, f)
  end

  function Filters.dropWhere(unwanted)
    local kept = {}
    for _, f in ipairs(db.window.filters) do
      if not unwanted(f) then kept[#kept + 1] = f end
    end
    db.window.filters = kept
  end

  function Filters.drop(id)
    Filters.dropWhere(function(f) return Filters.id(f) == id end)
  end

  -- The filters in use, as one line, or nil for none.
  function Filters.describe()
    local parts = {}
    for _, f in ipairs(db.window.filters) do parts[#parts + 1] = Filters.label(f) end
    if #parts > 0 then return table.concat(parts, ", ") end
  end

  -- Typed filters ----------------------------------------------------------
  -- "1g50s", "2g", "40s 5c" as copper. A number without a coin is nothing.
  function Filters.copper(text)
    local s = tostring(text):lower():gsub("%s", "")
    if s == "" then return nil end
    local total, pos = 0, 1
    while pos <= #s do
      local n, unit, stop = s:match("^(%d+%.?%d*)([gsc])()", pos)
      if not n then return nil end
      total = total + tonumber(n) * (unit == "g" and 10000 or unit == "s" and 100 or 1)
      pos = stop
    end
    return math.floor(total + 0.5)
  end

  function Filters.whole(text)
    local n = tonumber((tostring(text):gsub(",", "")))
    if n and n >= 0 and n == math.floor(n) then return n end
  end

  -- The field a typed value is for and the value, or nil and what is wanted.
  local function value(field, text)
    if field == "qty" then
      local n = Filters.whole(text)
      if not n then return nil, "a quantity is a whole number, as in qty<500" end
      return "qty", n
    elseif field == "price" then
      local c = Filters.copper(text)
      if not c then return nil, "a price needs its coins, as in price<2g50s" end
      return "price", c
    elseif field == "spread" then
      local pct = tonumber(text:match("^([%d%.]+)%%$"))
      if pct then return "pct", pct end
      local c = Filters.copper(text)
      if c then return "spread", c end
      local n = tonumber(text)
      -- A number with no coin is a share of the price: .25 is a quarter, 25%.
      if n and n >= 0 then return "pct", n <= 1 and n * 100 or n end
      return nil, "a spread is coins or a percentage, as in spread>5s or spread>25%"
    elseif field == "houses" then
      local n = tonumber(text)
      if not n or n < 1 or n > 3 or n ~= math.floor(n) then return nil, "houses is 1, 2 or 3, as in houses>=2" end
      return "houses", n
    end
    local n = QUALITY_WORDS[text] or tonumber(text)
    if not n or not QUALITY[n] then return nil, "a quality is poor, common, uncommon, rare or epic" end
    return "quality", n
  end

  -- Letters and digits only, and no plural s: "Trade Goods" and "tradegoods"
  -- are the same word, and so are "Herb" and "herbs".
  local function norm(s)
    s = s:lower():gsub("[^%w]", "")
    if #s > 3 and s:sub(-1) == "s" then s = s:sub(1, -2) end
    return s
  end

  -- The categories a word names, among those of the scanned items.
  local function categories(word)
    local classWord, subWord = word:match("^(.-)/(.+)$")
    local wanted = norm(classWord or word)
    local found = {}
    local cats = Data.cats()
    local classes = {}
    for class in pairs(cats) do classes[#classes + 1] = class end
    table.sort(classes)
    for _, class in ipairs(classes) do
      local isClass = norm(Data.catName(class)) == wanted
      if subWord then
        if isClass then
          for sub in pairs(cats[class]) do
            if norm(Data.catName(class, sub)) == norm(subWord) then found[#found + 1] = { k = "cat", class = class, sub = sub } end
          end
        end
      elseif isClass then
        found[#found + 1] = { k = "cat", class = class }
      else
        local subs = {}
        for sub in pairs(cats[class]) do subs[#subs + 1] = sub end
        table.sort(subs)
        for _, sub in ipairs(subs) do
          if norm(Data.catName(class, sub)) == wanted then found[#found + 1] = { k = "cat", class = class, sub = sub } end
        end
      end
    end
    return found
  end

  local function groupNamed(word)
    local g = Lists.group(word)
    if g then return g end
    for _, group in ipairs(db.groups) do
      if norm(group.name) == norm(word) then return group end
    end
  end

  -- One typed word as filters. Nothing means it is a word of a name; nil and
  -- a reason means it looked like a filter and couldn't be read.
  local function read(word)
    local lower = word:lower()
    local prefix, rest = lower:match("^(%a+):(.+)$")
    if prefix == "name" then
      return { { k = "name", text = rest } }
    elseif prefix == "group" then
      local g = groupNamed(rest)
      if not g then return nil, format("there is no group called %s", rest) end
      return { { k = "list", list = "g:" .. g.name } }
    elseif prefix == "cat" then
      local found = categories(rest)
      if #found == 0 then return nil, format("no category called %s among what was scanned", rest) end
      return found
    end
    local field, at, op, text = lower:match("^(%a+)@?(%a*)([<>=]+)(.+)$")
    local low, high
    if not field then
      field, at, low, high = lower:match("^(%a+)@?(%a*):(.-)%-(.+)$")
      op = "range"
    end
    if not field then
      field, at, text = lower:match("^(%a+)@?(%a*):(.+)$")
      op = "="
    end
    if field then
      local known = FIELDS[field]
      if not known then return nil, format("\"%s\" isn't something to filter on", field) end
      if not OPS[op] and op ~= "range" then return nil, format("\"%s\" isn't a comparison", op) end
      local f = { k = "num", op = op }
      if op == "range" then
        local lowField, highField
        lowField, f.v = value(known, low)
        if not lowField then return nil, f.v end
        highField, f.v2 = value(known, high)
        if not highField then return nil, f.v2 end
        if lowField ~= highField then return nil, "both ends of a range are coins, or both a percentage" end
        if f.v > f.v2 then return nil, "the first number of a range is the larger one" end
        f.f = lowField
      else
        f.f, f.v = value(known, text)
        if not f.f then return nil, f.v end
      end
      if at ~= "" then
        if known ~= "qty" and known ~= "price" then
          return nil, format("%s is between houses, so it takes no house", field)
        end
        f.at = AT_WORDS[at]
        if not f.at then return nil, format("%s isn't a house: use horde, alliance, shared, any or all", at) end
        if f.at == "sum" and known == "price" then return nil, "prices aren't added up: use a house, or any" end
      end
      return { f }
    end
    if WORDS[lower] then return { { k = "house", m = WORDS[lower] } } end
    if QUALITY_WORDS[lower] then return { { k = "num", f = "quality", op = "=", v = QUALITY_WORDS[lower] } } end
    if LIST_WORDS[lower] then return { { k = "list", list = LIST_WORDS[lower] } } end
    local g = groupNamed(word)
    if g then return { { k = "list", list = "g:" .. g.name } } end
    local found = categories(lower)
    if #found > 0 then return found end
    return {}
  end

  -- Splits typed text into words. A leading - or ! is "not"; a word wholly
  -- in quotes is the letters of a name, whatever it says.
  local function words(text)
    local list, i, n = {}, 1, #text
    while i <= n do
      local c = text:sub(i, i)
      if c:find("%s") then
        i = i + 1
      else
        local first, buf, no, literal = i, {}, false, false
        if c == "-" or c == "!" then
          no = true
          i = i + 1
        end
        local start = i
        while i <= n do
          c = text:sub(i, i)
          if c == '"' then
            local close = text:find('"', i + 1, true) or (n + 1)
            if i == start and (close >= n or text:sub(close + 1, close + 1):find("%s")) then literal = true end
            buf[#buf + 1] = text:sub(i + 1, close - 1)
            i = close + 1
          elseif c:find("%s") then
            break
          else
            buf[#buf + 1] = c
            i = i + 1
          end
        end
        list[#list + 1] = { text = table.concat(buf), raw = text:sub(first, i - 1), no = no, literal = literal }
      end
    end
    return list
  end

  -- What a quick scan was asked for by name: a list, a group or a
  -- category (two, when a word names two), as filters. Nil for anything else.
  function Filters.picks(text)
    text = strtrim(text)
    local lower = text:lower()
    if LIST_WORDS[lower] then return { { k = "list", list = LIST_WORDS[lower] } } end
    local g = groupNamed(text)
    if g then return { { k = "list", list = "g:" .. g.name } } end
    local found = categories(lower)
    if #found > 0 then return found end
  end

  -- Adds the filters in typed text to those in use. Returns the words that
  -- are no filter (they search names), and what couldn't be read.
  function Filters.apply(text)
    local left, errors, pendingNot = {}, {}, false
    local list = words(text)
    for index, word in ipairs(list) do
      local no = word.no or pendingNot
      pendingNot = false
      if word.text:lower() == "not" and not word.literal and not word.no and index < #list then
        pendingNot = true
      elseif word.text == "" then
        left[#left + 1] = word.raw
      else
        local found, why
        if word.literal then found = {} else found, why = read(word.text) end
        if not found then
          errors[#errors + 1] = format("%s: %s.", word.raw, why)
          left[#left + 1] = word.raw
        elseif #found == 0 then
          if no then
            Filters.add({ k = "name", text = word.text, no = true })
          else
            left[#left + 1] = word.raw
          end
        else
          for _, f in ipairs(found) do
            f.no = no or nil
            Filters.add(f)
          end
        end
      end
    end
    return table.concat(left, " "), errors
  end
end

---------------------------------------------------------------------------
-- The price window (/tuppence)
--
-- Left: the player's lists and the categories of what was scanned. Top: a
-- search box, the menus that add filters, and the filters in use as chips.
-- Right: the table, a fixed set of rows moved through with the mouse wheel
-- or its bar, as Hopscotch's window does. The menu, the two small forms and
-- the chips are Tuppence's own frames: the game's dropdown templates differ
-- between Classic Era and Forever.
---------------------------------------------------------------------------
local toggleWindow
local showMenu, askName     -- the window's menu and its box for a name, which the shopping page uses too

do
  local ROWS, ROW_HEIGHT, LEFT = 16, 20, 14
  local SIDE_ROWS, SIDE_HEIGHT, SIDE_WIDTH = 18, 18, 170
  local MARKS = 36                  -- room at the left of a row for its star and its circle
  local WHEEL_STEP = 3              -- rows per notch of the mouse wheel
  local CHIP_LINES, CHIP_HEIGHT = 2, 22
  local HIGHLIGHT = "Interface\\QuestFrame\\UI-QuestTitleHighlight"
  local ARROW_UP, ARROW_DOWN = "Interface\\Buttons\\UI-ScrollBar-ScrollUpButton-Up",
                               "Interface\\Buttons\\UI-ScrollBar-ScrollDownButton-Up"
  -- The raid markers: in both games since the start, and plain to read.
  local STAR, CIRCLE = "Interface\\TargetingFrame\\UI-RaidTargetingIcon_1",
                       "Interface\\TargetingFrame\\UI-RaidTargetingIcon_2"
  local NOTHING = {}                -- what a row holds when it shows nothing
  local WHITE, GREEN, RED, DIM = { 1, 1, 1 }, { 0.1, 1, 0.1 }, { 1, 0.3, 0.3 }, { 0.5, 0.5, 0.5 }

  -- Left to right, after the marks. align = "RIGHT" is for prices, and
  -- desc = true sorts largest first on the first click.
  local COLUMNS = {
    { key = "name", label = "Item", width = 220, font = "GameFontHighlight" },
    { key = "H", label = "Horde", width = 104, align = "RIGHT" },
    { key = "A", label = "Alliance", width = 104, align = "RIGHT" },
    { key = "S", label = "Shared", width = 104, align = "RIGHT" },
    { key = "spread", label = "Spread", width = 104, align = "RIGHT", desc = true },
    { key = "pct", label = "%", width = 56, align = "RIGHT", desc = true },
  }
  local TABLE_WIDTH = MARKS + 692   -- the columns' widths added up
  local TABLE_X = LEFT + SIDE_WIDTH + 10
  local WIDTH = TABLE_X + TABLE_WIDTH + 22 + LEFT
  local TOP = -134                  -- where the headings are
  local HEIGHT = -TOP + 20 + ROWS * ROW_HEIGHT + 34
  local CHIP_ROOM = WIDTH - 2 * LEFT - 70   -- "+3 more" sits at the right of the chips

  local t = { items = {}, offset = 0, syncing = false, headers = {}, rows = {} }
  local side = { entries = {}, offset = 0, syncing = false, rows = {}, open = {}, cats = {}, catsOf = nil }
  local chips = {}
  local search = ""
  local menu, editor, prompt        -- made the first time each is wanted

  -- The window works from things made once and kept, so that a click or a
  -- turn of the wheel never goes through a whole auction house again:
  --   the items                 Data.base, until the prices change
  --   each order asked for      orders, until the prices change
  --   the categories' names     side.cats, until the prices change
  --   a row's coins as text     on the item, until the window is next opened
  -- Only the rows on screen are ever drawn (ROWS of them). The items and
  -- their orders are a lot to hold for a big house, so they are let go once
  -- the window has been shut for a minute (KEEP), and made again when it is
  -- next opened.
  local KEEP = 60
  local draw
  local orders, ordersOf = {}, nil  -- "H+", "name-"... -> every item in that order, and the items they are of
  local showing = 0                 -- goes up each time the window is opened
  local namesAskedFor               -- the nameless items already handed to wantNames

  -- Names the saved data doesn't have are asked of the game a few at a time.
  local asked, waiting, queue = {}, {}, {}
  local filling, refreshDue = false, false
  local nameStamp, settling = 0, false

  -- What a name changes besides its own row (the order by name, a search)
  -- is put right once no name has come for two seconds: names come in
  -- hundreds, and each sort of a big house is a pause.
  local function settle()
    local stamp = nameStamp
    C_Timer.After(2, function()
      if stamp ~= nameStamp then return settle() end
      settling = false
      orders["name+"], orders["name-"] = nil, nil
      refreshWindow()
    end)
  end

  -- A name shows on its row within half a second.
  local function laterRefresh()
    nameStamp = nameStamp + 1
    if not settling then
      settling = true
      settle()
    end
    if refreshDue then return end
    refreshDue = true
    C_Timer.After(0.5, function()
      refreshDue = false
      if window and window:IsShown() then draw() end
    end)
  end

  local function learn(key)
    local name, _, quality = itemInfo(itemString(key))
    if str(name) then
      here.names[key] = named(name, quality)
      Data.named(key)
      return true
    end
    return false
  end

  local function fill()
    filling = false
    local n, changed = 0, false
    while n < 40 and #queue > 0 do
      local key = tremove(queue)
      if not here.names[key] then
        n = n + 1
        if learn(key) then
          changed = true
        else
          local id = splitKey(key)
          waiting[id] = waiting[id] or {}
          tinsert(waiting[id], key)
        end
      end
    end
    if #queue > 0 then
      filling = true
      C_Timer.After(0.25, fill)
    end
    if changed then laterRefresh() end
  end

  local function wantNames(keys)
    for _, key in ipairs(keys) do
      if not asked[key] then
        asked[key] = true
        queue[#queue + 1] = key
      end
    end
    if #queue > 0 and not filling then fill() end
  end

  -- The game has loaded an item it was asked about.
  function onItemInfo(id)
    local keys = num(id) and waiting[id]
    if not keys or not here then return end
    waiting[id] = nil
    local changed = false
    for _, key in ipairs(keys) do changed = learn(key) or changed end
    if changed then laterRefresh() end
  end

  local function sortOf()
    local s = db.window.sort
    local known = false
    for _, column in ipairs(COLUMNS) do known = known or column.key == s.key end
    if not known then s.key, s.reverse = "spread", false end
    s.reverse = s.reverse and true or false
    return s
  end

  local function byTie(a, b) return a.tie < b.tie end
  local function upwards(a, b)
    local x, y = a.by, b.by
    if x ~= y then return x < y end
    return a.tie < b.tie
  end
  local function downwards(a, b)
    local x, y = a.by, b.by
    if x ~= y then return x > y end
    return a.tie < b.tie
  end

  -- Every item in the order the headings ask for. Each order is made once
  -- and kept until the prices change. An item with no value for the column
  -- comes last either way.
  local function ordered()
    local all = Data.base()
    if ordersOf ~= all then orders, ordersOf = {}, all end
    local s = sortOf()
    local key, desc = s.key, false
    for _, column in ipairs(COLUMNS) do
      if column.key == key then desc = (column.desc or false) ~= s.reverse end
    end
    local id = key .. (desc and "-" or "+")
    local order = orders[id]
    if order then return order end
    local none = {}
    order = {}
    for i = 1, #all do
      local rec = all[i]
      local value
      if key == "name" then
        value = rec.lower
      elseif key == "spread" or key == "pct" then
        value = rec[key]
      else
        value = rec.price[key]
      end
      rec.by = value                -- what this sort compares
      if value == nil then none[#none + 1] = rec else order[#order + 1] = rec end
    end
    table.sort(order, desc and downwards or upwards)
    if #none > 0 then
      table.sort(none, byTie)
      local n = #order
      for i = 1, #none do order[n + i] = none[i] end
    end
    orders[id] = order
    return order
  end

  -- The items that pass the filters and the search box, in order; how many
  -- items there are in all; and the ones without a name yet.
  local function listItems()
    local _, total, unnamed = Data.base()
    local order = ordered()
    local filters = db.window.filters
    if search == "" and #filters == 0 then return order, total, unnamed end
    local pass = Filters.compile(filters)
    local list = {}
    for i = 1, #order do
      local rec = order[i]
      if (search == "" or rec.lower:find(search, 1, true)) and pass(rec) then list[#list + 1] = rec end
    end
    return list, total, unnamed
  end

  -- A row's prices as text, made the first time the item is drawn after the
  -- window is opened. Opening makes them again, since the game's own
  -- settings change how money is written.
  local function texts(rec)
    local text = rec.text
    if text and text.at == showing then return text end
    text = { at = showing, spread = rec.spread and coins(rec.spread, true) or "",
             pct = rec.pct and format("+%d%%", rec.pct) or "" }
    for _, m in ipairs(MARKETS) do
      local p = rec.price[m]
      text[m] = p and coins(p, true) or "-"
    end
    rec.text = text
    return text
  end

  function draw()
    local list = t.items
    local last = math.max(0, #list - ROWS)
    t.offset = math.max(0, math.min(t.offset, last))
    local old, own = {}, {}
    for _, m in ipairs(MARKETS) do
      old[m] = here[m] ~= nil and isOld(here[m].at)
      own[m] = here[m] and here[m].t or NOTHING     -- when a quick scan read each item
    end
    for i, row in ipairs(t.rows) do
      local rec = list[t.offset + i]
      row.item = rec or NOTHING
      if rec then
        local text = texts(rec)
        row.name:SetText(rec.name)
        row.spread:SetText(text.spread)
        row.pct:SetText(text.pct)
        local c = type(ITEM_QUALITY_COLORS) == "table" and rec.quality and ITEM_QUALITY_COLORS[rec.quality]
        if c then row.name:SetTextColor(c.r, c.g, c.b) else row.name:SetTextColor(0.6, 0.6, 0.6) end
        local wide = rec.spread and rec.spread > 0
        for _, m in ipairs(MARKETS) do
          local p = rec.price[m]
          row[m]:SetText(text[m])
          local colour, at = WHITE, num(own[m][rec.key])
          if (at and isOld(at)) or (not at and old[m]) then
            colour = DIM
          elseif wide and p == rec.low then
            colour = GREEN
          elseif wide and p == rec.high then
            colour = RED
          end
          row[m]:SetTextColor(colour[1], colour[2], colour[3])
        end
        row.star.on = Lists.has("fav", rec.key)
        row.star.icon:SetAlpha(row.star.on and 1 or 0.12)
        row.eye.on = Lists.has("watch", rec.key)
        row.eye.icon:SetAlpha(row.eye.on and 1 or 0.12)
        row.stripe:SetShown((t.offset + i) % 2 == 0)
        row:Show()
      else
        row:Hide()
      end
    end
    t.syncing = true   -- moving the bar here mustn't scroll the list again
    t.bar:SetMinMaxValues(0, last)
    t.bar:SetValue(t.offset)
    t.bar:SetShown(last > 0)
    t.syncing = false
    local s = sortOf()
    for key, header in pairs(t.headers) do
      header.arrow:SetShown(key == s.key)
      if key == s.key then
        header.arrow:SetTexture((header.desc ~= s.reverse) and ARROW_DOWN or ARROW_UP)
      end
    end
  end

  -- The list on the left ---------------------------------------------------
  -- The categories of what is scanned and the kinds in each, by name. Made
  -- once for a list of items.
  local function categoryList()
    local all, _, _, cats = Data.base()
    if side.catsOf == all then return side.cats end
    local classes = {}
    for class in pairs(cats) do
      local pick = { k = "cat", class = class }
      local entry = { class = class, text = Data.catName(class), pick = pick, id = Filters.id(pick), subs = {} }
      for sub in pairs(cats[class]) do
        local subPick = { k = "cat", class = class, sub = sub }
        entry.subs[#entry.subs + 1] = { text = Data.catName(class, sub), pick = subPick, id = Filters.id(subPick) }
      end
      table.sort(entry.subs, function(a, b) return a.text < b.text end)
      classes[#classes + 1] = entry
    end
    table.sort(classes, function(a, b) return a.text < b.text end)
    side.cats, side.catsOf = classes, all
    return classes
  end

  local function sideEntries()
    local list, picked = {}, false
    -- "on" or "not" for each filter in use, by what it picks.
    local states = {}
    for _, f in ipairs(db.window.filters) do
      picked = picked or f.k == "cat" or f.k == "list"
      local id = Filters.id(f)
      if states[id] == nil then states[id] = f.no and "not" or "on" end
    end
    list[1] = { text = "Everything", all = true, state = not picked and "on" or false }
    list[2] = { text = "Favourites", icon = STAR, pick = { k = "list", list = "fav" } }
    list[3] = { text = "Watch list", icon = CIRCLE, pick = { k = "list", list = "watch" } }
    list[4] = { text = "My groups", header = true }
    for _, g in ipairs(db.groups) do
      list[#list + 1] = { text = g.name, indent = true, group = g.name, pick = { k = "list", list = "g:" .. g.name } }
    end
    list[#list + 1] = { text = "+ New group", indent = true, newGroup = true }
    list[#list + 1] = { text = "Categories", header = true }
    for _, c in ipairs(categoryList()) do
      local entry = { text = c.text, class = c.class, pick = c.pick, state = states[c.id] or false, expand = false }
      list[#list + 1] = entry
      -- A category with one kind in it is nothing to open.
      if #c.subs > 1 then
        local inUse = false
        for _, sub in ipairs(c.subs) do inUse = inUse or states[sub.id] ~= nil end
        entry.expand = (side.open[c.class] or inUse) and "open" or "shut"
        if entry.expand == "open" then
          for _, sub in ipairs(c.subs) do
            list[#list + 1] = { text = sub.text, indent = true, pick = sub.pick, state = states[sub.id] or false }
          end
        end
      end
    end
    for _, e in ipairs(list) do
      if e.pick and e.state == nil then e.state = states[Filters.id(e.pick)] or false end
    end
    return list
  end

  local function drawSide()
    local list = sideEntries()
    side.entries = list
    local last = math.max(0, #list - SIDE_ROWS)
    side.offset = math.max(0, math.min(side.offset, last))
    for i, row in ipairs(side.rows) do
      local e = list[side.offset + i]
      row.entry = e or NOTHING
      if e then
        row.state = e.state or false
        row.expand = e.expand or false
        row.label:SetText((e.indent and "   " or "") .. e.text .. (e.state == "not" and " (not)" or ""))
        if e.header then
          row.label:SetTextColor(1, 0.82, 0)
        elseif e.state == "on" then
          row.label:SetTextColor(0.1, 1, 0.1)
        elseif e.state == "not" then
          row.label:SetTextColor(1, 0.3, 0.3)
        else
          row.label:SetTextColor(1, 1, 1)
        end
        row.mark:SetShown(e.state == "on" or e.state == "not")
        row.icon:SetShown(e.icon ~= nil)
        if e.icon then row.icon:SetTexture(e.icon) end
        row.plus:SetShown(e.expand == "open" or e.expand == "shut")
        if e.expand then
          row.plus:SetTexture(e.expand == "open" and "Interface\\Buttons\\UI-MinusButton-Up"
                              or "Interface\\Buttons\\UI-PlusButton-Up")
        end
        row:Show()
      else
        row:Hide()
      end
    end
    side.syncing = true
    side.bar:SetMinMaxValues(0, last)
    side.bar:SetValue(side.offset)
    side.bar:SetShown(last > 0)
    side.syncing = false
  end

  -- The filters in use, as chips ---------------------------------------------
  local function makeChip(index)
    local chip = CreateFrame("Button", nil, window)
    chip.index = index
    chip:SetHeight(CHIP_HEIGHT - 4)
    local bg = chip:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    bg:SetColorTexture(1, 0.82, 0, 0.12)
    chip:SetHighlightTexture(HIGHLIGHT, "ADD")
    chip.label = chip:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    chip.label:SetPoint("LEFT", 6, 0)
    chip.x = CreateFrame("Button", nil, chip)
    chip.x:SetSize(14, 14)
    chip.x:SetPoint("RIGHT", -3, 0)
    chip.x:SetNormalTexture("Interface\\Buttons\\UI-StopButton")
    chip.x:SetHighlightTexture("Interface\\Buttons\\UI-StopButton", "ADD")
    chip:SetScript("OnClick", function(self)
      local f = db.window.filters[self.index]
      if not f then return end
      f.no = not f.no or nil
      t.offset = 0
      refreshWindow()
    end)
    chip.x:SetScript("OnClick", function()
      tremove(db.window.filters, chip.index)
      t.offset = 0
      refreshWindow()
    end)
    chip:SetScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_TOP")
      GameTooltip:AddLine("Click to turn this filter round (\"not\"). The x takes it off.", 1, 1, 1, true)
      GameTooltip:Show()
    end)
    chip:SetScript("OnLeave", function() GameTooltip:Hide() end)
    chips[index] = chip
    return chip
  end

  local function drawChips()
    local filters = db.window.filters
    local x, line, shown = 0, 1, 0
    for i, f in ipairs(filters) do
      local chip = chips[i] or makeChip(i)
      chip.label:SetText((f.no and "|cffff6060" or "") .. Filters.label(f) .. (f.no and "|r" or ""))
      local width = math.floor(chip.label:GetStringWidth() + 0.5) + 28
      if x > 0 and x + width > CHIP_ROOM then x, line = 0, line + 1 end
      if line > CHIP_LINES then
        chip:Hide()
      else
        chip:SetWidth(width)
        chip:ClearAllPoints()
        chip:SetPoint("TOPLEFT", window, "TOPLEFT", LEFT + x, -84 - (line - 1) * CHIP_HEIGHT)
        chip:Show()
        shown = shown + 1
      end
      x = x + width + 4
    end
    for i = #filters + 1, #chips do chips[i]:Hide() end
    window.more:SetText(#filters > shown and format("+%d more", #filters - shown) or "")
    window.clear:SetShown(#filters > 0)
  end

  -- Shows what is so now: the filters, the lists, the order. It works from
  -- what is kept; whoever changes the prices says so with Data.changed.
  function refreshWindow()
    if not window or not window:IsShown() or not here then return end
    local list, total, unnamed = listItems()
    t.items = list
    draw()
    drawSide()
    drawChips()
    local now, parts = time(), {}
    for _, m in ipairs(MARKETS) do
      local s = here[m]
      parts[#parts + 1] = COLOR[m] .. LABEL[m] .. "|r " .. (s and (s.at > 0 and ago(now - s.at) or "in part") or "never")
    end
    window.status:SetText("Scanned: " .. table.concat(parts, ", "))
    if #list == total then
      window.count:SetText(plural(total, "item", "items"))
    else
      window.count:SetText(format("%s of %s", commas(#list), plural(total, "item", "items")))
    end
    if #list > 0 then
      t.empty:Hide()
    else
      local filters = db.window.filters
      local f = filters[1]
      if total == 0 then
        t.empty:SetText("Nothing scanned yet. Open an auction house and press Scan, or type /tuppence scan.")
      elseif search == "" and #filters == 1 and f.f == "houses" and f.op == ">=" and f.v == 2 and not f.no then
        t.empty:SetText(format("No item has a price at two auction houses yet. Take the \"Two houses or more\" "
                               .. "filter off to see all %s.", commas(total)))
      else
        t.empty:SetText("Nothing matches.")
      end
      t.empty:Show()
    end
    if unnamed ~= namesAskedFor then
      namesAskedFor = unnamed
      wantNames(unnamed)
    end
  end

  local function filtersChanged()
    t.offset = 0
    refreshWindow()
  end

  -- The menu, and the two small forms ----------------------------------------
  -- entries: { text =, fn = } to click, or { text =, title = true }.
  function showMenu(anchor, entries)
    if not menu then
      menu = CreateFrame("Frame", "TuppenceMenu", UIParent)
      menu:Hide()
      menu:SetFrameStrata("FULLSCREEN_DIALOG")
      menu:EnableMouse(true)
      menu:SetClampedToScreen(true)
      local bg = menu:CreateTexture(nil, "BACKGROUND")
      bg:SetAllPoints()
      bg:SetColorTexture(0.05, 0.05, 0.05, 0.96)
      menu.rows = {}
      -- A click anywhere else shuts the menu.
      menu.catcher = CreateFrame("Button", nil, UIParent)
      menu.catcher:SetFrameStrata("FULLSCREEN")
      menu.catcher:SetAllPoints(UIParent)
      menu.catcher:RegisterForClicks("AnyUp")
      menu.catcher:SetScript("OnClick", function() menu:Hide() end)
      menu.catcher:Hide()
      menu:SetScript("OnHide", function() menu.catcher:Hide() end)
      tinsert(UISpecialFrames, "TuppenceMenu")  -- Escape shuts it
    end
    local width = 150
    for i, e in ipairs(entries) do
      local row = menu.rows[i]
      if not row then
        row = CreateFrame("Button", nil, menu)
        row:SetHeight(18)
        row:SetPoint("TOPLEFT", 4, -4 - (i - 1) * 18)
        row:SetPoint("RIGHT", -4, 0)
        row:SetHighlightTexture(HIGHLIGHT, "ADD")
        row.label = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
        row.label:SetPoint("LEFT", 6, 0)
        row.entry = NOTHING
        row:SetScript("OnClick", function(self)
          local entry = self.entry
          menu:Hide()
          if entry.fn then entry.fn() end
        end)
        menu.rows[i] = row
      end
      row.entry = e
      row.label:SetText(e.title and ("|cffffd100" .. e.text .. "|r") or e.text)
      row:SetEnabled(not e.title)
      row:Show()
      width = math.max(width, math.floor(row.label:GetStringWidth() + 0.5) + 28)
    end
    for i = #entries + 1, #menu.rows do menu.rows[i]:Hide() end
    menu:SetSize(width, #entries * 18 + 8)
    menu:ClearAllPoints()
    menu:SetPoint("TOPLEFT", anchor, "BOTTOMLEFT", 0, -2)
    menu.catcher:Show()
    menu:Show()
  end

  local function form(name, width, height)
    local f = CreateFrame("Frame", name, UIParent, "BasicFrameTemplateWithInset")
    f:Hide()
    f:SetSize(width, height)
    f:SetFrameStrata("FULLSCREEN_DIALOG")
    f:SetClampedToScreen(true)
    f:EnableMouse(true)
    tinsert(UISpecialFrames, name)
    f.error = f:CreateFontString(nil, "ARTWORK", "GameFontRedSmall")
    f.error:SetPoint("BOTTOMLEFT", 14, 40)
    f.error:SetWidth(width - 28)
    f.error:SetJustifyH("LEFT")
    f.ok = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
    f.ok:SetSize(80, 22)
    f.ok:SetPoint("BOTTOMRIGHT", -12, 12)
    return f
  end

  local function box(parent, width)
    local b = CreateFrame("EditBox", nil, parent, "InputBoxTemplate")
    b:SetSize(width, 20)
    b:SetAutoFocus(false)
    b:SetScript("OnEscapePressed", function() parent:Hide() end)
    return b
  end

  -- Asks for a name. onAccept gets what was typed and returns why it won't
  -- do, or nothing when it will. The box sits over the price window, or
  -- over the frame given.
  local function ask(title, onAccept, over)
    if not prompt then
      prompt = form("TuppencePrompt", 280, 120)
      prompt.box = box(prompt, 230)
      prompt.box:SetPoint("TOPLEFT", 24, -36)
      prompt.box:SetMaxLetters(30)
      prompt.ok:SetText("OK")
      local function accept()
        local why = prompt.onAccept(strtrim(prompt.box:GetText() or ""))
        if why then prompt.error:SetText(why) else prompt:Hide() end
      end
      prompt.ok:SetScript("OnClick", accept)
      prompt.box:SetScript("OnEnterPressed", accept)
    end
    prompt.onAccept = onAccept
    if type(prompt.TitleText) == "table" then prompt.TitleText:SetText(title) end
    prompt.box:SetText("")
    prompt.error:SetText("")
    prompt:ClearAllPoints()
    prompt:SetPoint("CENTER", over or window, "CENTER", 0, 40)
    prompt:Show()
    prompt.box:SetFocus()
  end
  askName = ask

  -- A new group, with an item in it when key is given.
  local function askGroup(key)
    ask("A name for the group", function(name)
      local g, why = Lists.newGroup(name)
      if not g then return why end
      if key then g.items[key] = true end
      refreshWindow()
    end)
  end

  -- The form for a filter on a number: a house where that means something,
  -- and a least and a most, either of which can be left empty.
  local FORMS = {
    price = { title = "Price", hint = "Coins, as in 1g 50s. Leave a box empty for no limit.",
              houses = { "any", "H", "A", "S" }, bad = "a price needs its coins, as in 1g 50s." },
    spread = { title = "Spread in coin", hint = "Coins, as in 5s. Leave a box empty for no limit.",
               bad = "a spread in coin needs its coins, as in 5s." },
    pct = { title = "Spread in percent", hint = "A number, as in 25 for 25%. Leave a box empty for no limit.",
            bad = "give a number, as in 25." },
    qty = { title = "Quantity on sale", hint = "Whole numbers. Leave a box empty for no limit.",
            houses = { "any", "H", "A", "S", "sum" }, bad = "a quantity is a whole number." },
  }
  local HOUSE_TEXT = { any = "At any house", H = "At Horde", A = "At Alliance", S = "At Shared",
                       sum = "All houses added up" }

  local function readNumber(field, text)
    text = strtrim(text or "")
    if text == "" then return nil, false end
    local n
    if field == "price" or field == "spread" then
      n = Filters.copper(text)
    elseif field == "pct" then
      n = tonumber((text:gsub("%%$", "")))
      if n and n < 0 then n = nil end
    else
      n = Filters.whole(text)
    end
    return n, n == nil
  end

  local function openEditor(anchor, field)
    if not editor then
      editor = form("TuppenceEditor", 300, 170)
      editor.house = CreateFrame("Button", nil, editor, "UIPanelButtonTemplate")
      editor.house:SetSize(170, 22)
      editor.house:SetPoint("TOPLEFT", 14, -32)
      editor.house:SetScript("OnClick", function(self)
        local houses = FORMS[editor.field].houses
        editor.at = editor.at % #houses + 1
        self:SetText(HOUSE_TEXT[houses[editor.at]])
      end)
      local from = editor:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      from:SetPoint("TOPLEFT", 16, -66)
      from:SetText("from")
      editor.from = box(editor, 90)
      editor.from:SetPoint("LEFT", from, "RIGHT", 10, 0)
      local to = editor:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      to:SetPoint("LEFT", editor.from, "RIGHT", 10, 0)
      to:SetText("to")
      editor.to = box(editor, 90)
      editor.to:SetPoint("LEFT", to, "RIGHT", 10, 0)
      editor.hint = editor:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
      editor.hint:SetPoint("TOPLEFT", 16, -92)
      editor.hint:SetWidth(268)
      editor.hint:SetJustifyH("LEFT")
      editor.ok:SetText("Add")
      local function accept()
        local kind = FORMS[editor.field]
        local low, lowBad = readNumber(editor.field, editor.from:GetText())
        local high, highBad = readNumber(editor.field, editor.to:GetText())
        if lowBad or highBad then
          editor.error:SetText(kind.bad)
        elseif not low and not high then
          editor.error:SetText("give at least one number.")
        elseif low and high and low > high then
          editor.error:SetText("the first number is the larger one.")
        else
          local f = { k = "num", f = editor.field, at = kind.houses and kind.houses[editor.at] or nil }
          if low and high then
            f.op, f.v, f.v2 = "range", low, high
          elseif low then
            f.op, f.v = ">=", low
          else
            f.op, f.v = "<=", high
          end
          Filters.add(f)
          editor:Hide()
          filtersChanged()
        end
      end
      editor.ok:SetScript("OnClick", accept)
      editor.from:SetScript("OnEnterPressed", accept)
      editor.to:SetScript("OnEnterPressed", accept)
    end
    local kind = FORMS[field]
    editor.field, editor.at = field, 1
    if type(editor.TitleText) == "table" then editor.TitleText:SetText(kind.title) end
    editor.house:SetShown(kind.houses ~= nil)
    editor.house:SetText(HOUSE_TEXT.any)
    editor.from:SetText("")
    editor.to:SetText("")
    editor.hint:SetText(kind.hint)
    editor.error:SetText("")
    editor:ClearAllPoints()
    editor:SetPoint("TOPLEFT", anchor, "BOTTOMLEFT", 0, -2)
    editor:Show()
    editor.from:SetFocus()
  end

  -- What the buttons and the rows open ---------------------------------------
  local function adds(f)
    return function()
      Filters.add(f)
      filtersChanged()
    end
  end

  local function addMenu(anchor)
    local entries = { { text = "Quality", title = true } }
    for quality = 0, 4 do
      entries[#entries + 1] = { text = Filters.QUALITY[quality],
                                fn = adds({ k = "num", f = "quality", op = "=", v = quality }) }
    end
    entries[#entries + 1] = { text = "Priced at", title = true }
    for _, m in ipairs(MARKETS) do
      entries[#entries + 1] = { text = LABEL[m], fn = adds({ k = "house", m = m }) }
    end
    entries[#entries + 1] = { text = "Two houses or more", fn = adds({ k = "num", f = "houses", op = ">=", v = 2 }) }
    entries[#entries + 1] = { text = "Numbers", title = true }
    for _, field in ipairs({ "price", "spread", "pct", "qty" }) do
      entries[#entries + 1] = { text = FORMS[field].title .. "...", fn = function() openEditor(anchor, field) end }
    end
    showMenu(anchor, entries)
  end

  -- The Quick scan button's menu: the lists, then the categories of what
  -- was scanned. A category with several kinds opens a second menu of them.
  function quickMenu(anchor)
    local market = marketHere()
    local function scans(f) return function() startScan({ f }) end end
    local function size(items)
      local n = 0
      for _ in pairs(items) do n = n + 1 end
      return n
    end
    local function byName(list)
      table.sort(list, function(a, b)
        if a.name ~= b.name then return a.name < b.name end
        return a.id < b.id
      end)
      return list
    end
    local entries = { { text = "Quick scan" .. (market and (" (" .. LABEL[market] .. ")") or ""), title = true } }
    for _, list in ipairs({ "watch", "fav" }) do
      entries[#entries + 1] = { text = format("%s (%d)", Lists.label(list), size(Lists.items(list))),
                                fn = scans({ k = "list", list = list }) }
    end
    for _, g in ipairs(db.groups) do
      entries[#entries + 1] = { text = format("%s (%d)", g.name, size(g.items)),
                                fn = scans({ k = "list", list = "g:" .. g.name }) }
    end
    local cats, classes = Data.cats(), {}
    for class in pairs(cats) do classes[#classes + 1] = { id = class, name = Data.catName(class) } end
    if #classes > 0 then entries[#entries + 1] = { text = "Categories", title = true } end
    for _, class in ipairs(byName(classes)) do
      local kinds = {}
      for sub in pairs(cats[class.id]) do kinds[#kinds + 1] = { id = sub, name = Data.catName(class.id, sub) } end
      if #kinds < 2 then
        entries[#entries + 1] = { text = class.name, fn = scans({ k = "cat", class = class.id }) }
      else
        entries[#entries + 1] = { text = class.name .. "...", fn = function()
          local inner = { { text = class.name, title = true },
                          { text = "All " .. class.name, fn = scans({ k = "cat", class = class.id }) } }
          for _, kind in ipairs(byName(kinds)) do
            inner[#inner + 1] = { text = kind.name, fn = scans({ k = "cat", class = class.id, sub = kind.id }) }
          end
          showMenu(anchor, inner)
        end }
      end
    end
    showMenu(anchor, entries)
  end

  local function saveSet(name)
    local bad = Lists.badName(name, "set of filters")
    if bad then return bad end
    local copy = Filters.clean(db.window.filters)
    for _, s in ipairs(db.sets) do
      if s.name:lower() == name:lower() then
        s.name, s.filters = name, copy
        return
      end
    end
    tinsert(db.sets, { name = name, filters = copy })
  end

  local function savedMenu(anchor)
    local entries = { { text = "Saved filters", title = true } }
    for _, s in ipairs(db.sets) do
      entries[#entries + 1] = { text = s.name, fn = function()
        db.window.filters = Filters.clean(s.filters)
        filtersChanged()
      end }
    end
    entries[#entries + 1] = { text = "Save these as...", fn = function() ask("A name for these filters", saveSet) end }
    for i, s in ipairs(db.sets) do
      entries[#entries + 1] = { text = "Delete " .. s.name, fn = function()
        if db.sets[i] == s then tremove(db.sets, i) end
      end }
    end
    showMenu(anchor, entries)
  end

  local function rowMenu(row)
    local rec = row.item
    if rec == NOTHING then return end
    local key = rec.key
    local function toggles(list)
      return function()
        Lists.toggle(list, key)
        refreshWindow()
      end
    end
    local entries = {
      { text = rec.name, title = true },
      { text = Lists.has("fav", key) and "No longer a favourite" or "Favourite", fn = toggles("fav") },
      { text = Lists.has("watch", key) and "Stop watching" or "Watch", fn = toggles("watch") },
      { text = "Groups", title = true },
    }
    for _, g in ipairs(db.groups) do
      entries[#entries + 1] = { text = (g.items[key] and "Take off " or "Add to ") .. g.name,
                                fn = toggles("g:" .. g.name) }
    end
    entries[#entries + 1] = { text = "New group with this...", fn = function() askGroup(key) end }
    local shopping = {}
    for _, list in ipairs(db.shop) do
      if not list.recipes then shopping[#shopping + 1] = list end
    end
    if #shopping > 0 then entries[#entries + 1] = { text = "Shopping lists", title = true } end
    for _, list in ipairs(shopping) do
      local at = Shop.has(list, { i = key })
      entries[#entries + 1] = { text = (at and "Take off " or "Add to ") .. list.name, fn = function()
        if at then
          tremove(list.lines, at)
        else
          local added, why = Shop.add(list, { i = key })
          if not added then say("%s", why) end
        end
        Shop.refresh()
      end }
    end
    showMenu(row.name, entries)
  end

  local function sideClick(row, button)
    local e = row.entry
    if e == NOTHING or e.header then return end
    if e.newGroup then
      askGroup(nil)
    elseif e.all then
      Filters.dropWhere(function(f) return f.k == "cat" or f.k == "list" end)
      filtersChanged()
    elseif button == "RightButton" then
      if e.group then
        showMenu(row, { { text = e.group, title = true },
                        { text = "Delete this group", fn = function()
                          Lists.dropGroup(e.group)
                          filtersChanged()
                        end } })
      elseif e.expand then
        side.open[e.class] = e.expand ~= "open"
        drawSide()
      end
    else
      local pick, id = e.pick, Filters.id(e.pick)
      if IsShiftKeyDown and IsShiftKeyDown() == true then
        if e.state == "not" then
          Filters.drop(id)
        else
          Filters.add({ k = pick.k, class = pick.class, sub = pick.sub, list = pick.list, no = true })
        end
      elseif IsControlKeyDown and IsControlKeyDown() == true then
        if e.state == "on" then Filters.drop(id) else Filters.add(pick) end
      else
        -- A plain click: this and nothing else of its kind, or off again.
        local others = false
        for _, f in ipairs(db.window.filters) do
          others = others or (f.k == pick.k and not f.no and Filters.id(f) ~= id)
        end
        if e.state == "on" and not others then
          Filters.drop(id)
          if e.expand then side.open[e.class] = false end
        else
          Filters.dropWhere(function(f) return f.k == pick.k and not f.no end)
          Filters.add(pick)
          if e.expand then side.open[e.class] = true end
        end
      end
      filtersChanged()
    end
  end

  -- Building it ----------------------------------------------------------------
  local function hint(frame, anchor, ...)
    local lines = { ... }
    frame:HookScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, anchor)
      for i, line in ipairs(lines) do
        if i == 1 then GameTooltip:AddLine(line) else GameTooltip:AddLine(line, 1, 1, 1, true) end
      end
      GameTooltip:Show()
    end)
    frame:HookScript("OnLeave", function() GameTooltip:Hide() end)
  end

  local function makeBar(owner, frame, width, height, redraw)
    local bar = CreateFrame("Slider", nil, window)
    bar:SetPoint("TOPLEFT", frame, "TOPRIGHT", 4, 0)
    bar:SetSize(width, height)
    bar:SetOrientation("VERTICAL")
    bar:EnableMouse(true)
    bar:SetThumbTexture("Interface\\Buttons\\UI-ScrollBar-Knob")
    local knob = bar:GetThumbTexture()
    if type(knob) == "table" then   -- cut to the size the game's own scroll bars use
      knob:SetSize(width, 24)
      knob:SetTexCoord(0.2, 0.8, 0.125, 0.875)
    end
    bar:SetValueStep(1)
    bar:SetObeyStepOnDrag(true)
    local track = bar:CreateTexture(nil, "BACKGROUND")
    track:SetAllPoints()
    track:SetColorTexture(0, 0, 0, 0.35)
    bar:SetScript("OnValueChanged", function(_, value)
      if owner.syncing then return end
      owner.offset = math.floor(value + 0.5)
      redraw()
    end)
    return bar
  end

  local function buildTop()
    window.status = window:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    window.status:SetPoint("TOPLEFT", LEFT, -34)
    window.status:SetJustifyH("LEFT")

    window.search = CreateFrame("EditBox", "TuppenceWindowSearch", window, "SearchBoxTemplate")
    window.search:SetSize(260, 20)
    window.search:SetPoint("TOPLEFT", LEFT + 6, -56)
    window.search:SetAutoFocus(false)
    window.search:SetMaxLetters(120)
    local function searchFor(text)
      text = strtrim(((text or ""):gsub('"', ""))):lower()
      if text == search then return false end
      search = text
      return true
    end
    -- Hooked, not set: the box's own scripts show its hint and its clear
    -- button, and drop the cursor on Enter.
    window.search:HookScript("OnTextChanged", function(self)
      if searchFor(self:GetText()) then filtersChanged() end
    end)
    -- Enter turns the words that are filters into chips; the rest stay.
    window.search:HookScript("OnEnterPressed", function(self)
      local left, errors = Filters.apply(self:GetText() or "")
      for _, line in ipairs(errors) do say("%s", line) end
      self:SetText(left)
      searchFor(left)
      filtersChanged()
    end)
    hint(window.search, "ANCHOR_BOTTOMRIGHT", "Search or filter",
         "Type part of a name to find items.",
         "Type filters and press Enter to add them: qty<500 spread>25% -herb",
         "/tuppence help filters lists the words.")

    window.add = CreateFrame("Button", nil, window, "UIPanelButtonTemplate")
    window.add:SetSize(84, 22)
    window.add:SetPoint("LEFT", window.search, "RIGHT", 12, 0)
    window.add:SetText("+ Filter")
    window.add:SetScript("OnClick", function(self) addMenu(self) end)

    window.saved = CreateFrame("Button", nil, window, "UIPanelButtonTemplate")
    window.saved:SetSize(70, 22)
    window.saved:SetPoint("LEFT", window.add, "RIGHT", 6, 0)
    window.saved:SetText("Saved")
    window.saved:SetScript("OnClick", function(self) savedMenu(self) end)

    window.clear = CreateFrame("Button", nil, window, "UIPanelButtonTemplate")
    window.clear:SetSize(80, 22)
    window.clear:SetPoint("TOPRIGHT", -LEFT - 4, -55)
    window.clear:SetText("Clear all")
    window.clear:SetScript("OnClick", function()
      db.window.filters = {}
      filtersChanged()
    end)

    window.chips = chips
    window.more = window:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    window.more:SetPoint("TOPRIGHT", -LEFT - 4, -84 - (CHIP_LINES - 1) * CHIP_HEIGHT - 3)
  end

  local function buildSide()
    side.frame = CreateFrame("Frame", nil, window)
    side.frame:SetPoint("TOPLEFT", LEFT, TOP)
    side.frame:SetSize(SIDE_WIDTH - 16, SIDE_ROWS * SIDE_HEIGHT)
    side.frame:EnableMouseWheel(true)
    side.frame:SetScript("OnMouseWheel", function(_, delta)
      side.offset = side.offset - delta * WHEEL_STEP
      drawSide()
    end)
    for i = 1, SIDE_ROWS do
      local row = CreateFrame("Button", nil, side.frame)
      row:SetSize(SIDE_WIDTH - 16, SIDE_HEIGHT)
      row:SetPoint("TOPLEFT", 0, -(i - 1) * SIDE_HEIGHT)
      row:RegisterForClicks("LeftButtonUp", "RightButtonUp")
      row:SetHighlightTexture(HIGHLIGHT, "ADD")
      row.mark = row:CreateTexture(nil, "BACKGROUND")
      row.mark:SetAllPoints()
      row.mark:SetColorTexture(1, 0.82, 0, 0.1)
      row.label = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      row.label:SetPoint("LEFT", 4, 0)
      row.label:SetWidth(SIDE_WIDTH - 52)
      row.label:SetJustifyH("LEFT")
      row.label:SetWordWrap(false)
      row.icon = row:CreateTexture(nil, "ARTWORK")
      row.icon:SetSize(12, 12)
      row.icon:SetPoint("RIGHT", -18, 0)
      row.plus = row:CreateTexture(nil, "ARTWORK")
      row.plus:SetSize(12, 12)
      row.plus:SetPoint("RIGHT", -2, 0)
      row.entry, row.state, row.expand = NOTHING, false, false
      row:SetScript("OnClick", sideClick)
      row:SetScript("OnEnter", function(self)
        local e = self.entry
        if e == NOTHING or e.header or e.newGroup or e.all then return end
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GameTooltip:AddLine(e.text)
        GameTooltip:AddLine("Click: only this. Ctrl-click: this as well.", 1, 1, 1, true)
        GameTooltip:AddLine("Shift-click: everything but this.", 1, 1, 1, true)
        if e.expand then GameTooltip:AddLine("Right-click: open or shut it.", 1, 1, 1, true) end
        if e.group then GameTooltip:AddLine("Right-click: delete the group.", 1, 1, 1, true) end
        GameTooltip:Show()
      end)
      row:SetScript("OnLeave", function() GameTooltip:Hide() end)
      side.rows[i] = row
    end
    side.bar = makeBar(side, side.frame, 12, SIDE_ROWS * SIDE_HEIGHT, drawSide)
    window.side = side
  end

  local function buildTable()
    local x = MARKS
    for _, column in ipairs(COLUMNS) do
      column.x = x
      x = x + column.width
      local right = column.align == "RIGHT"
      local header = CreateFrame("Button", nil, window)
      header:SetSize(column.width, 18)
      header:SetPoint("TOPLEFT", TABLE_X + column.x, TOP)
      header:SetHighlightTexture(HIGHLIGHT, "ADD")
      local text = header:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
      text:SetPoint(right and "RIGHT" or "LEFT", right and -4 or 4, 0)
      text:SetText(column.label)
      header.arrow = header:CreateTexture(nil, "OVERLAY")
      header.arrow:SetSize(12, 12)
      if right then
        header.arrow:SetPoint("RIGHT", text, "LEFT", -1, 0)
      else
        header.arrow:SetPoint("LEFT", text, "RIGHT", 1, 0)
      end
      header.arrow:SetTexCoord(0.2, 0.8, 0.2, 0.8)
      header.arrow:Hide()
      header.desc = column.desc or false
      header:SetScript("OnClick", function()
        local s = sortOf()
        if s.key == column.key then
          s.reverse = not s.reverse
        else
          s.key, s.reverse = column.key, false
        end
        filtersChanged()
      end)
      t.headers[column.key] = header
    end
    local rule = window:CreateTexture(nil, "ARTWORK")
    rule:SetColorTexture(1, 0.82, 0, 0.25)
    rule:SetSize(TABLE_WIDTH, 1)
    rule:SetPoint("TOPLEFT", TABLE_X, TOP - 18)

    t.frame = CreateFrame("Frame", nil, window)
    t.frame:SetPoint("TOPLEFT", TABLE_X, TOP - 20)
    t.frame:SetSize(TABLE_WIDTH, ROWS * ROW_HEIGHT)
    t.frame:EnableMouseWheel(true)
    t.frame:SetScript("OnMouseWheel", function(_, delta)
      t.offset = t.offset - delta * WHEEL_STEP
      draw()
    end)
    for i = 1, ROWS do
      local row = CreateFrame("Button", nil, t.frame)
      row:SetSize(TABLE_WIDTH, ROW_HEIGHT)
      row:SetPoint("TOPLEFT", 0, -(i - 1) * ROW_HEIGHT)
      row:RegisterForClicks("LeftButtonUp", "RightButtonUp")
      row:SetHighlightTexture(HIGHLIGHT, "ADD")
      row.stripe = row:CreateTexture(nil, "BACKGROUND")
      row.stripe:SetAllPoints()
      row.stripe:SetColorTexture(1, 1, 1, 0.04)
      for _, column in ipairs(COLUMNS) do
        local cell = row:CreateFontString(nil, "ARTWORK", column.font or "GameFontHighlightSmall")
        cell:SetPoint("LEFT", column.x + 4, 0)
        cell:SetWidth(column.width - 8)
        cell:SetJustifyH(column.align or "LEFT")
        cell:SetWordWrap(false)
        row[column.key] = cell
      end
      row.item = NOTHING
      -- The star and the circle: bright when the item is on that list.
      local function mark(texture, left, list, what)
        local b = CreateFrame("Button", nil, row)
        b:SetSize(14, 14)
        b:SetPoint("LEFT", left, 0)
        b.icon = b:CreateTexture(nil, "ARTWORK")
        b.icon:SetAllPoints()
        b.icon:SetTexture(texture)
        b.on = false
        b:SetScript("OnClick", function()
          if row.item == NOTHING then return end
          Lists.toggle(list, row.item.key)
          refreshWindow()
        end)
        hint(b, "ANCHOR_TOP", what)
        return b
      end
      row.star = mark(STAR, 3, "fav", "Favourite: click to add or take off.")
      row.eye = mark(CIRCLE, 19, "watch", "Watch list: after a scan, chat says if its price changed.")
      -- The item's own tooltip, which carries the three price lines.
      row:SetScript("OnEnter", function(self)
        if self.item == NOTHING then return end
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        pcall(GameTooltip.SetHyperlink, GameTooltip, itemString(self.item.key))
      end)
      row:SetScript("OnLeave", function() GameTooltip:Hide() end)
      row:SetScript("OnClick", function(self, button)
        if button == "RightButton" then rowMenu(self) else linkClick(self.item.key) end
      end)
      t.rows[i] = row
    end

    t.empty = t.frame:CreateFontString(nil, "ARTWORK", "GameFontDisable")
    t.empty:SetPoint("TOP", 0, -40)
    t.empty:SetWidth(460)
    t.empty:Hide()
    t.bar = makeBar(t, t.frame, 16, ROWS * ROW_HEIGHT, draw)
  end

  local function build()
    window = CreateFrame("Frame", "TuppenceWindow", UIParent, "BasicFrameTemplateWithInset")
    window:Hide()
    window:SetSize(WIDTH, HEIGHT)
    window:SetPoint("CENTER")
    window:SetFrameStrata("DIALOG")
    window:SetClampedToScreen(true)
    window:SetMovable(true)
    window:EnableMouse(true)
    window:RegisterForDrag("LeftButton")
    window:SetScript("OnDragStart", window.StartMoving)
    window:SetScript("OnDragStop", window.StopMovingOrSizing)
    if type(window.TitleText) == "table" then window.TitleText:SetText("Tuppence") end
    tinsert(UISpecialFrames, "TuppenceWindow")  -- Escape closes it
    window.table = t

    buildTop()
    buildSide()
    buildTable()

    window.count = window:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    window.count:SetPoint("BOTTOMLEFT", LEFT, 12)
    local foot = window:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    foot:SetPoint("BOTTOMRIGHT", -LEFT, 12)
    foot:SetText("Prices are the lowest buyout for one. Click a heading to sort, right-click a row for its lists.")

    window:SetScript("OnShow", function()
      showing = showing + 1
      refreshWindow()
    end)
    window:SetScript("OnHide", function()
      if menu then menu:Hide() end
      if editor then editor:Hide() end
      if prompt then prompt:Hide() end
      local shut = showing
      C_Timer.After(KEEP, function()
        if showing ~= shut or window:IsShown() then return end   -- opened since
        Data.changed()
        orders, ordersOf = {}, nil
        t.items = {}
        side.entries, side.cats, side.catsOf = {}, {}, nil
        for _, row in ipairs(t.rows) do row.item = NOTHING end
      end)
    end)
  end

  function toggleWindow()
    if not window then build() end
    if window:IsShown() then window:Hide() else window:Show() end
  end
end

---------------------------------------------------------------------------
-- The shopping page
--
-- A page of Tuppence's own laid over the inside of the game's auction
-- window, opened from a tab-shaped button after the game's tabs. Nothing of
-- the game's window is written to: its tabs are only told to look picked or
-- not (PanelTemplates_SelectTab and _DeselectTab, which call the tab's own
-- widget methods), and each gets a hook that shuts the page when clicked.
--
-- TuppenceDB.shop = { { name = "Tailoring", lines = { { w = "fine thread" }, { i = <item> } } } }
-- for the whole account. A line is words to search names for, or one item
-- as prices are keyed. Favourites, the watch list and the groups can be
-- searched as they are.
--
-- A search is a quiet quick scan (see Scanning): it saves prices as one
-- does and hands the page what it found. Clicking a result reads that
-- item's lots. On Classic Era that is the same kind of search for its
-- name, keeping every lot. On Forever it is C_AuctionHouse.SendSearchQuery
-- for the item, which gives goods sold by the piece a line per price and
-- anything else a line per auction; nothing is saved from it.
--
-- Buying is a buyout, never a bid, and always asks first (TuppenceBuy). The
-- call that spends the gold is made from the click on that question's Buy
-- button, since both games want a key or a mouse button behind it:
--   Classic Era   PlaceAuctionBid("list", index, buyout), the index being
--                 where the lot is in the list the game holds at that
--                 moment. If it isn't there, its page is asked for again.
--   Forever       C_AuctionHouse.PlaceBid(auctionID, buyout) for an item.
--                 For goods StartCommoditiesPurchase(item, how many) from
--                 the page's Buy button, the house's quote, and then
--                 ConfirmCommoditiesPurchase from the question's.
---------------------------------------------------------------------------
do
  -- Rows of the table and of the list at its left. Forever's auction window
  -- is the taller one and gets more of each (set when the page is made).
  local ROWS, ROW_HEIGHT = 12, 20
  local SIDE_ROWS, SIDE_HEIGHT, SIDE_WIDTH = 12, 16, 170
  local SIDE_TOP = 34               -- room for the two tabs above the list
  local WHEEL_STEP = 3              -- rows per notch of the mouse wheel
  local MOST_RECENT = 20            -- searches the Recent tab keeps
  local MOST_LINES, WORDS_MAX = 60, 63
  local MOST_RECIPES, MOST_TIMES = 40, 999
  local RECEIVED = "Missing materials"    -- the entry that holds what another addon sent
  local QUIET, WAIT, TICK = 30, 10, 0.1   -- seconds: a silent search, a silent purchase, between looks
  local HIGHLIGHT = "Interface\\QuestFrame\\UI-QuestTitleHighlight"
  local WHITE, DIM = { 1, 1, 1 }, { 0.5, 0.5, 0.5 }
  local NOTHING = {}
  local START = "Pick a list at the left, or type what you are after."
  local SCAN_RUNNING = "A scan is running: wait for it, or stop it with its button."
  local HOUSE_BUSY = "Wait for the auction house to answer first."
  local TABLE_X, TABLE_WIDTH = 6 + SIDE_WIDTH + 10, 590
  local NEED_X, NEED_WIDTH = 156, 70      -- the "To buy" column, out of the names' room
  local COLUMNS = { { x = 0, width = 226 }, { x = 226, width = 76, align = "RIGHT" }, { x = 302, width = 96, align = "RIGHT" },
                    { x = 398, width = 96, align = "RIGHT" }, { x = 494, width = 96, align = "RIGHT" } }
  local HEADS = { lots = { "Lots", "", "Each", "For the lot", "" },
                  goods = { "On sale", "", "Each", "To buy this far", "" } }
  -- Where the page sits in each game's auction window: inside its border,
  -- under a band beside the portrait that holds the search box. Worked out
  -- from Blizzard's layout files, not yet seen in game.
  local INSETS = { era = { left = 18, top = -72, right = -8, bottom = 38, bandX = 74, bandY = -34 },
                   forever = { left = 4, top = -62, right = -4, bottom = 28, bandX = 62, bandY = -24 } }
  -- Tab templates to try, the game's own first. Without one the button is a
  -- plain one beside Quick scan.
  local TEMPLATES = { era = { "CharacterFrameTabButtonTemplate" },
                      forever = { "AuctionHouseFrameTabTemplate", "PanelTabButtonTemplate" } }

  local page, tab, confirm
  local tabbed = false              -- our button is a tab among the game's
  local hooked = setmetatable({}, { __mode = "k" })   -- the game's tabs that shut the page
  -- What the page is doing: view is "results", "lots" or "goods"; busy is
  -- what it waits for ("search", "lots", "check", "quote", "buying");
  -- picked is the list picked at the left; pending is the purchase the
  -- question is about; reading, quoting and buying are Forever's waits.
  local st = { view = "results", fresh = true }
  local results = { rows = {}, offset = 0, note = "" }
  local lots = { rows = {}, offset = 0, note = "", total = 0 }
  local side = { rows = {}, entries = {}, offset = 0 }
  -- How many of an item were bought since a mailbox was last open: they are
  -- in the mail, where the game's own count doesn't see them.
  local mailed = {}
  local draw, drawSide, drawBuy, readLots, shut, letGo   -- set further down

  local function capital(text) return text:sub(1, 1):upper() .. text:sub(2) end

  local function setStatus(text)
    st.status = text
    if page then page.status:SetText(text) end
  end

  -- Shopping lists ---------------------------------------------------------
  function Shop.list(name)
    local lower = tostring(name):lower()
    for i, list in ipairs(db.shop) do
      if list.name:lower() == lower then return list, i end
    end
  end

  -- The new list, or nil and why not. A recipe list is one with recipes:
  -- a list of { name =, n = how often it is made, mats = { { i =, n = } } }.
  function Shop.newList(name, ofRecipes)
    name = strtrim(tostring(name or ""))
    local bad = Lists.badName(name, ofRecipes and "recipe list" or "shopping list")
    if bad then return nil, bad end
    local there = Shop.list(name)
    if there then
      return nil, format("there is already a %s list called %s.", there.recipes and "recipe" or "shopping", there.name)
    end
    local list = { name = name, lines = {}, recipes = ofRecipes and {} or nil }
    tinsert(db.shop, list)
    return list
  end

  function Shop.dropList(list)
    for i, other in ipairs(db.shop) do
      if other == list then tremove(db.shop, i) break end
    end
    if st.picked and st.picked.shop == list then st.picked = nil end
  end

  -- Where a line is on a list: an item by its number, words in any case.
  function Shop.has(list, line)
    for i, other in ipairs(list.lines) do
      if line.i and other.i == line.i then return i end
      if line.w and other.w and other.w:lower() == line.w:lower() then return i end
    end
  end

  -- True, or nil and why not.
  function Shop.add(list, line)
    if #list.lines >= MOST_LINES then return nil, format("a shopping list holds %d lines at most.", MOST_LINES) end
    tinsert(list.lines, line)
    return true
  end

  -- One more of a recipe on a recipe list. Gives how many times it is made
  -- now, or nil and why not.
  function Shop.addRecipe(list, recipe)
    for _, r in ipairs(list.recipes) do
      if r.name == recipe.name then
        r.n, r.mats = math.min(MOST_TIMES, r.n + 1), recipe.mats
        Shop.refresh()
        return r.n
      end
    end
    if #list.recipes >= MOST_RECIPES then return nil, format("a recipe list holds %d recipes at most.", MOST_RECIPES) end
    tinsert(list.recipes, { name = recipe.name, n = 1, mats = recipe.mats })
    Shop.refresh()
    return 1
  end

  function Shop.recipesOnly(list)
    return format("%s holds %s: add them with the button on your profession window.", list.name,
                  #list.recipes == 0 and "no recipes yet" or "recipes")
  end

  -- Words as a search takes them, or nil and (unless there are none) why not.
  function Shop.words(text)
    text = strtrim(tostring(text or ""))
    if text == "" then return nil end
    if #text > WORDS_MAX then return nil, format("A search takes %d letters at most.", WORDS_MAX) end
    if text:find("|", 1, true) then return nil, "A search can't have | in it." end
    return text
  end

  local function goodKey(key)
    if type(key) == "number" then return key > 0 and key == math.floor(key) end
    return type(key) == "string" and key:find("^%d+:%-?%d+$") ~= nil
  end

  local function whole(n, most) return type(n) == "number" and n >= 1 and n <= most and n == math.floor(n) end

  local function cleanRecipes(saved)
    local kept = {}
    for _, r in ipairs(saved) do
      if type(r) == "table" and type(r.name) == "string" and r.name ~= "" and #kept < MOST_RECIPES then
        local mats = {}
        for _, m in ipairs(type(r.mats) == "table" and r.mats or NOTHING) do
          if type(m) == "table" and goodKey(m.i) and whole(m.n, 1e6) then mats[#mats + 1] = { i = m.i, n = m.n } end
        end
        if #mats > 0 then kept[#kept + 1] = { name = r.name, n = whole(r.n, MOST_TIMES) and r.n or 1, mats = mats } end
      end
    end
    return kept
  end

  -- The saved lists with everything that isn't sound left out.
  function Shop.clean(saved)
    local kept = {}
    for _, list in ipairs(type(saved) == "table" and saved or NOTHING) do
      if type(list) == "table" and type(list.name) == "string" and list.name ~= "" then
        local lines, recipes = {}, type(list.recipes) == "table" and cleanRecipes(list.recipes) or nil
        for _, line in ipairs(not recipes and type(list.lines) == "table" and list.lines or NOTHING) do
          if type(line) == "table" and #lines < MOST_LINES then
            if goodKey(line.i) then
              lines[#lines + 1] = { i = line.i }
            elseif type(line.w) == "string" and Shop.words(line.w) == line.w then
              lines[#lines + 1] = { w = line.w }
            end
          end
        end
        kept[#kept + 1] = { name = list.name, lines = lines, recipes = recipes }
      end
    end
    return kept
  end

  -- What recipes take ------------------------------------------------------
  -- How many of each material in all, and the materials in order.
  local function needs(recipes)
    local need, order = {}, {}
    for _, r in ipairs(recipes) do
      for _, m in ipairs(r.mats) do
        if not need[m.i] then need[m.i], order[#order + 1] = 0, m.i end
        need[m.i] = need[m.i] + m.n * r.n
      end
    end
    return need, order
  end

  -- How many the player has in the bags and the bank, by the game's count.
  local function owned(key)
    local count = (type(C_Item) == "table" and C_Item.GetItemCount) or GetItemCount
    if type(count) ~= "function" then return 0 end
    return num(count((splitKey(key)), true)) or 0
  end

  local function leftToBuy(need, key)
    return math.max(0, (need[key] or 0) - owned(key) - (mailed[key] or 0))
  end

  -- For the results on show: how many more of an item to buy, or nil when
  -- they aren't a recipe list's.
  local function toBuy(key)
    if results.need and key then return leftToBuy(results.need, key) end
  end

  -- A mailbox is open: what was bought goes from there into the bags.
  function Shop.collected() mailed = {} end

  -- The items some names belong to: what was scanned under a name, when
  -- that is one item, else what the game itself knows by it.
  local function itemsNamed(wanted)
    local found = {}
    for key, saved in pairs(here.names) do
      local name = type(saved) == "string" and saved:sub(2)
      if name and wanted[name] then found[name] = found[name] == nil and key or false end
    end
    local instant = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant
    for name in pairs(wanted) do
      if not found[name] and type(instant) == "function" then
        local worked, id = pcall(instant, name)
        found[name] = worked and num(id) or nil
      end
    end
    return found
  end

  -- What another addon says is still missing, as a recipe list: wants is
  -- { { name =, n = } }. Its amounts are what to buy, so what the player
  -- has now is put on top, for leftToBuy to take off again. Sent a second
  -- time, the new amounts take the old ones' place. Gives the list, how
  -- many materials are on it and the names nothing is known by, or nil and
  -- why not.
  function Shop.receive(name, wants)
    name = strtrim(str(name) or "")
    local wanted, names = {}, {}
    for _, want in ipairs(wants) do
      if not wanted[want.name] then wanted[want.name], names[#names + 1] = 0, want.name end
      wanted[want.name] = wanted[want.name] + want.n
    end
    local ids, mats, unknown = itemsNamed(wanted), {}, {}
    for _, itemName in ipairs(names) do
      local id = ids[itemName]
      if id then
        mats[#mats + 1] = { i = id, n = wanted[itemName] + owned(id) + (mailed[id] or 0) }
      else
        unknown[#unknown + 1] = itemName
      end
    end
    if #mats == 0 then return nil, "there is no material on that list Tuppence knows." end
    local list, why = Shop.list(name), nil
    if list and not list.recipes then
      name = name:sub(1, 20) .. " materials"      -- the player's own list keeps its name
      list = Shop.list(name)
    end
    if not list then list, why = Shop.newList(name, true) end
    if not list then return nil, why end
    if not list.recipes then return nil, format("%s is a shopping list of your own.", list.name) end
    for i, r in ipairs(list.recipes) do
      if r.name == RECEIVED then tremove(list.recipes, i) break end
    end
    local added, full = Shop.addRecipe(list, { name = RECEIVED, mats = mats })
    if not added then return nil, full end
    return list, #mats, unknown
  end

  -- Recent searches: what was typed into the search box, newest first, each
  -- once, as it was last typed. TuppenceDB.recent = { "linen", "rune" }.
  function Shop.cleanRecent(saved)
    local kept, seen = {}, {}
    for _, words in ipairs(type(saved) == "table" and saved or NOTHING) do
      words = type(words) == "string" and Shop.words(words)
      if words and not seen[words:lower()] and #kept < MOST_RECENT then
        seen[words:lower()], kept[#kept + 1] = true, words
      end
    end
    return kept
  end

  local function forget(words)
    for i, other in ipairs(db.recent) do
      if other:lower() == words:lower() then tremove(db.recent, i) return end
    end
  end

  local function remember(words)
    forget(words)
    tinsert(db.recent, 1, words)
    while #db.recent > MOST_RECENT do tremove(db.recent) end
  end

  -- The lists changed: here, or somewhere else (a command, the price
  -- window's menu, a profession window).
  function Shop.refresh()
    if results.of then results.need = needs(results.of) end
    if page and page:IsShown() then draw() end
  end

  -- Searching --------------------------------------------------------------
  local function whyNot(why, label)
    if why == "busy" then return SCAN_RUNNING end
    if why == "unreadable" then return "This game's auction house is one Tuppence can't read." end
    if why == "shut" then return "Open an auction house first." end
    if why == "market" then
      return "Tuppence can't tell which auction house this is. Type /tuppence market horde, alliance or shared."
    end
    if why == "empty" then return format("%s has nothing in it to search for.", label) end
    return format("Nothing in %s has a name to search for yet. Try again in a moment.", label)
  end

  -- Starts a quiet quick scan for the page. what is what the page is busy
  -- with until it ends: "search", "lots" or "check".
  local function begin(pick, what, opts)
    opts.quiet = true
    st.busy = what
    local started, why, label = startScan({ pick }, opts)
    if not started then
      st.busy = nil
      setStatus(whyNot(why, label))
    end
    return started
  end

  local function nameOf(key, s)
    local saved = (s and s.names[key]) or here.names[key]
    if saved then return saved:sub(2), tonumber(saved:sub(1, 1)) or 1 end
    local name, _, quality = itemInfo(itemString(key))
    return str(name) or ("item " .. tostring(key)), num(quality) or 1
  end

  -- A finished search: a row for each item it was sent for, each item its
  -- words turned up, and each lot of words that found nothing.
  local function showResults(s)
    local rows, seen, onSale, gone = {}, {}, 0, 0
    local function add(key)
      if seen[key] then return end
      seen[key] = true
      local name, quality = nameOf(key, s)
      rows[#rows + 1] = { key = key, name = name, quality = quality, qty = s.qty[key], price = s.prices[key],
                          itemKey = s.keys[key] }
      if s.qty[key] then onSale = onSale + 1 else gone = gone + 1 end
    end
    for key in pairs(s.wanted) do add(key) end
    for key in pairs(s.byWords) do add(key) end
    for key in pairs(results.need or NOTHING) do
      if not seen[key] then      -- the player has enough: it wasn't looked for
        local name, quality = nameOf(key, s)
        rows[#rows + 1] = { key = key, name = name, quality = quality, enough = true }
      end
    end
    for _, search in ipairs(s.searches) do
      if search.words and search.found == 0 then
        rows[#rows + 1] = { words = search.text, name = search.text }
        gone = gone + 1
      end
    end
    table.sort(rows, function(a, b)
      local an, bn = a.name:lower(), b.name:lower()
      if an ~= bn then return an < bn end
      return tostring(a.key) < tostring(b.key)
    end)
    local found = "nothing on sale"
    if onSale > 0 then
      found = plural(onSale, "item", "items") .. " on sale" .. (gone > 0 and format(", %d not", gone) or "")
    end
    results.rows, results.offset, results.market = rows, 0, s.market
    results.note = onSale > 0 and "Click an item for its lots." or ""
    results.status = format("%s at the %s house: %s.", s.label, LABEL[s.market], found)
    if s.skipped > 0 then
      results.status = results.status .. format(" %s no name to search for yet.",
                                                s.skipped == 1 and "1 item has" or (s.skipped .. " items have"))
    end
    st.view = "results"
    setStatus(results.status)
    draw()
  end

  local function runSearch(pick)
    letGo()        -- a new search takes the place of lots still being read
    if st.busy or scanning() then
      setStatus(scanning() and SCAN_RUNNING or HOUSE_BUSY)
      return
    end
    local started = begin(pick, "search", {
      progress = function(s)
        if #s.searches > 1 then
          setStatus(format("Searching the %s house: %d of %d...", LABEL[s.market], s.at - 1, #s.searches))
        else
          setStatus(format("Searching the %s house...", LABEL[s.market]))
        end
      end,
      done = function(s)
        st.busy = nil
        showResults(s)
      end,
      stopped = function(why)
        st.busy = nil
        results.status = why and format("The search stopped: %s.", why) or "The search stopped."
        setStatus(results.status)
        draw()
      end,
    })
    if started then
      st.view, results.rows, results.offset, results.note = "results", {}, 0, ""
      results.of, results.need = pick.recipes, pick.need
      lots.rows, lots.chosen = {}, nil
      draw()
    end
    return started
  end

  local function searchWords()
    local words, why = Shop.words(page.search:GetText())
    if not words then
      setStatus(why or "Type what to search for first.")
      return
    end
    if runSearch({ k = "shop", label = '"' .. words .. '"', lines = { { w = words } } }) then
      remember(words)
      if page then drawSide() end
    end
  end

  -- Looks for what recipes take and the player doesn't have yet.
  local function searchRecipes(label, recipes)
    local need, order = needs(recipes)
    local lines = {}
    for _, key in ipairs(order) do
      if leftToBuy(need, key) > 0 then lines[#lines + 1] = { i = key } end
    end
    if #lines == 0 then
      setStatus(format("You have everything %s takes, in your bags and bank.", label))
      return
    end
    runSearch({ k = "shop", label = label, lines = lines, recipes = recipes, need = need })
  end

  local function searchList()
    local picked = st.picked
    if not picked then
      setStatus("Pick a list at the left first.")
    elseif picked.shop and picked.shop.recipes then
      if #picked.shop.recipes == 0 then
        setStatus(Shop.recipesOnly(picked.shop))
      else
        searchRecipes(picked.shop.name, picked.shop.recipes)
      end
    elseif picked.shop then
      runSearch({ k = "shop", label = picked.shop.name, lines = picked.shop.lines })
    else
      runSearch({ k = "list", list = picked.list })
    end
  end

  -- Lots -------------------------------------------------------------------
  local function leftOut(bare, own)
    local parts = {}
    if bare > 0 then parts[1] = bare == 1 and "1 lot has no buyout" or (commas(bare) .. " lots have no buyout") end
    if own > 0 and #parts > 0 then
      parts[2] = own == 1 and "1 is your own" or (commas(own) .. " are your own")
    elseif own > 0 then
      parts[1] = own == 1 and "1 lot is your own" or (commas(own) .. " lots are your own")
    end
    return table.concat(parts, " and ") .. ": not listed."
  end

  -- After the lots of an item from a recipe list: how many are needed.
  local function needed()
    local n = toBuy(lots.key)
    if not n then return "" end
    return n > 0 and format(" You need %s.", commas(n)) or " You have all you need."
  end

  -- The lots just read say how things stand now, so the item's line among
  -- the results is brought up to date for when the player goes back to them.
  local function freshen(qty, price)
    for _, rec in ipairs(results.rows) do
      if rec.key == lots.key then rec.qty, rec.price = qty, price end
    end
  end

  -- all: the item's lots, each { count =, buyout = or nil, mine = } and
  -- where to find it again (page on Classic Era, aid on Forever). Lots of
  -- the same size at the same price share a line.
  local function showLots(all, prefix)
    local groups, byId, own, bare, n = {}, {}, 0, 0, 0
    for _, lot in ipairs(all) do
      if lot.mine then
        own = own + 1
      elseif not lot.buyout then
        bare = bare + 1
      else
        n = n + 1
        local id = lot.count .. "x" .. lot.buyout
        local g = byId[id]
        if not g then
          g = { count = lot.count, buyout = lot.buyout, members = {} }
          byId[id], groups[#groups + 1] = g, g
        end
        g.members[#g.members + 1] = lot
      end
    end
    table.sort(groups, function(a, b)
      local ua, ub = a.buyout / a.count, b.buyout / b.count
      if ua ~= ub then return ua < ub end
      return a.buyout < b.buyout
    end)
    lots.rows, lots.offset, lots.chosen, lots.total, lots.goods = groups, 0, nil, n, false
    lots.note = (own > 0 or bare > 0) and leftOut(bare, own) or (n > 0 and "Click a line, then Buy." or "")
    lots.status = format("%s at the %s house: %s to buy.", lots.name, LABEL[lots.market] or "?",
                         n == 0 and "no lots" or plural(n, "lot", "lots")) .. needed()
    st.view = "lots"
    dbg("shopping: %s of %s read (%d your own, %d with no buyout).", plural(#all, "lot", "lots"), lots.name, own, bare)
    setStatus((prefix or "") .. lots.status)
    draw()
  end

  -- Reads the lots on show once more. keep leaves "How many" as it is.
  local function again(prefix, keep)
    readLots({ key = lots.key, name = lots.name, itemKey = lots.itemKey }, prefix, keep)
  end

  local function readLegacy(prefix)
    begin({ k = "shop", label = lots.name, lines = { { i = lots.key } } }, "lots", {
      lots = true,
      done = function(s)
        st.busy = nil
        local all = {}
        for _, lot in ipairs(s.list) do
          if lot.key == lots.key then all[#all + 1] = lot end
        end
        freshen(s.qty[lots.key], s.prices[lots.key])
        showLots(all, prefix)
      end,
      stopped = function(why)
        st.busy = nil
        setStatus(why and format("The lots couldn't be read: %s.", why) or "The lots weren't read: the search was stopped.")
        draw()
      end,
    })
  end

  -- Forever: one search for the item, and more of its answer asked for
  -- until the house says that is all.
  local function ready()
    local isReady = C_AuctionHouse.IsThrottledMessageSystemReady
    return type(isReady) ~= "function" or isReady() == true
  end

  local function sameKey(a, b)
    return type(a) == "table" and num(a.itemID) == b.itemID
           and (num(a.itemSuffix) or 0) == (num(b.itemSuffix) or 0)
           and (num(a.itemLevel) or 0) == (num(b.itemLevel) or 0)
  end

  local function sortsFor(goods)
    local order, sorts = Enum and Enum.AuctionHouseSortOrder, {}
    if type(order) == "table" then
      for _, name in ipairs(goods and { "Price" } or { "Buyout", "Bid" }) do
        if order[name] then sorts[#sorts + 1] = { sortOrder = order[name], reverseSort = false } end
      end
    end
    return sorts
  end

  -- The player's own, or another of the account's characters': neither can be bought.
  local function mineIn(row)
    return (not isSecret(row.containsOwnerItem) and row.containsOwnerItem == true)
           or (not isSecret(row.containsAccountItem) and row.containsAccountItem == true)
  end

  -- Goods come a line per price. A purchase takes the cheapest first, so
  -- each line says what everything down to it would cost.
  local function showGoods(prefix)
    local id, rows, own, hidden, all, low = lots.itemKey.itemID, {}, 0, false, 0, nil
    for i = 1, num(C_AuctionHouse.GetNumCommoditySearchResults(id)) or 0 do
      local r = C_AuctionHouse.GetCommoditySearchResultInfo(id, i)
      local qty, unit = type(r) == "table" and num(r.quantity), type(r) == "table" and num(r.unitPrice)
      if not qty or not unit then
        hidden = true      -- a price the game won't show: what lies beyond it can't be added up
        break
      end
      local mine = math.min(qty, num(r.numOwnerItems) or (mineIn(r) and qty or 0))
      own, all = own + mine, all + qty
      if not low or unit < low then low = unit end
      if qty > mine then rows[#rows + 1] = { qty = qty - mine, unit = unit } end
    end
    table.sort(rows, function(a, b) return a.unit < b.unit end)
    local total, cost = 0, 0
    for _, row in ipairs(rows) do
      total, cost = total + row.qty, cost + row.qty * row.unit
      row.upTo, row.cost = total, cost
    end
    if not hidden then freshen(all > 0 and all or nil, low) end
    local notes = {}
    if own > 0 then notes[1] = (own == 1 and "1 is" or (commas(own) .. " are")) .. " your own: not counted." end
    if hidden then notes[#notes + 1] = "Some prices are hidden just now." end
    if #notes == 0 and total > 0 then notes[1] = "Type how many, or click a line for everything down to it." end
    lots.rows, lots.offset, lots.chosen, lots.total, lots.goods = rows, 0, nil, total, true
    lots.note = table.concat(notes, " ")
    lots.status = format("%s at the %s house: %s to buy.", lots.name, LABEL[lots.market] or "?",
                         total == 0 and "none" or commas(total)) .. needed()
    st.view = "goods"
    -- A recipe list says how many: as many of them as there are.
    local want = lots.fill and toBuy(lots.key) or 0
    lots.fill = false
    if want > 0 and total > 0 then page.many:SetText(tostring(math.min(want, total))) end
    setStatus((prefix or "") .. lots.status)
    draw()
  end

  local function showModern(prefix)
    st.reading, st.busy = nil, nil
    if lots.goods then return showGoods(prefix) end
    local key, all, qty, low = lots.itemKey, {}, 0, nil
    for i = 1, num(C_AuctionHouse.GetNumItemSearchResults(key)) or 0 do
      local r = C_AuctionHouse.GetItemSearchResultInfo(key, i)
      if type(r) == "table" then
        local aid, buyout = num(r.auctionID), num(r.buyoutAmount)
        local lot = { count = num(r.quantity) or 1, buyout = aid and buyout and buyout > 0 and buyout or nil,
                      aid = aid, mine = mineIn(r) }
        all[#all + 1] = lot
        qty = qty + lot.count
        if lot.buyout and (not low or lot.buyout / lot.count < low) then low = math.floor(lot.buyout / lot.count) end
      end
    end
    freshen(qty > 0 and qty or nil, low)
    showLots(all, prefix)
  end

  local function stepLots(r)
    local now, key, house = GetTime(), lots.itemKey, C_AuctionHouse
    local quiet = now - r.heardAt > QUIET
    if r.state == "send" then
      if ready() then
        dbg("shopping: SendSearchQuery for item %d, suffix %d, level %d.", key.itemID, num(key.itemSuffix) or 0,
            num(key.itemLevel) or 0)
        r.state, r.heardAt, quiet = "wait", now, false
        house.SendSearchQuery(key, sortsFor(lots.goods), false)
      end
    elseif r.got then
      local full
      if lots.goods then full = house.HasFullCommoditySearchResults(key.itemID) else full = house.HasFullItemSearchResults(key) end
      if full == true then return showModern(r.prefix) end
      if r.asked and now - r.askedAt > WAIT then r.asked = false end   -- that one got lost
      if not r.asked and ready() then
        r.asked, r.askedAt = true, now
        if lots.goods then house.RequestMoreCommoditySearchResults(key.itemID) else house.RequestMoreItemSearchResults(key) end
      end
    end
    if quiet then
      st.reading, st.busy = nil, nil
      setStatus("The lots couldn't be read: the auction house stopped answering.")
      draw()
    end
  end

  local function tickLots(r)
    if st.reading ~= r then return end
    stepLots(r)
    if st.reading == r then C_Timer.After(TICK, function() tickLots(r) end) end
  end

  local function readModern(prefix)
    local key = lots.itemKey
    if type(key) ~= "table" or type(C_AuctionHouse.SendSearchQuery) ~= "function" then
      setStatus(format("Search for %s again first: its lots can't be asked for just now.", lots.name))
      return
    end
    local info = C_AuctionHouse.GetItemKeyInfo and C_AuctionHouse.GetItemKeyInfo(key)
    lots.goods = type(info) == "table" and not isSecret(info.isCommodity) and info.isCommodity == true
    st.view = lots.goods and "goods" or "lots"
    local now = GetTime()
    local r = { state = "send", heardAt = now, askedAt = now, got = false, asked = false, prefix = prefix }
    st.reading, st.busy = r, "lots"
    tickLots(r)
  end

  -- The house has answered a search for one item. Which kind of answer it
  -- is says whether the item is goods.
  local function heard(goods, what, event)
    local r, key = st.reading, lots.itemKey
    if not r or r.state ~= "wait" then return end
    if goods then
      if num(what) ~= key.itemID then return end
    elseif not sameKey(what, key) then
      return
    end
    lots.goods = goods
    r.got, r.heardAt = true, GetTime()
    if event:find("ADDED$") then
      r.asked = false
    elseif debugging then
      local n
      if goods then n = C_AuctionHouse.GetNumCommoditySearchResults(key.itemID) else n = C_AuctionHouse.GetNumItemSearchResults(key) end
      n = num(n) or 0
      dbg("shopping: %s: %s of %s.", event, goods and plural(n, "price", "prices") or plural(n, "auction", "auctions"),
          lots.name)
    end
  end

  function readLots(rec, prefix, keep)
    if scanning() then
      setStatus(SCAN_RUNNING)
      return
    end
    if confirm then confirm:Hide() end
    lots.key, lots.name, lots.itemKey, lots.market = rec.key, rec.name, rec.itemKey, results.market
    lots.rows, lots.offset, lots.chosen, lots.total, lots.note = {}, 0, nil, 0, ""
    if not keep then page.many:SetText("") end
    lots.fill = not keep
    if st.view == "results" then st.view = "lots" end
    setStatus(format("Reading the lots of %s...", rec.name))
    if game == "forever" then readModern(prefix) else readLegacy(prefix) end
    draw()
  end

  -- Buying -----------------------------------------------------------------
  local function canPay(cost)
    local money = type(GetMoney) == "function" and num(GetMoney())
    if money and money < cost then
      setStatus(format("You don't have %s.", coins(cost, true)))
      return false
    end
    return true
  end

  -- Classic Era: where a lot like this one is in the list the game holds
  -- now, which is the only place a bid can be made from.
  local function held(g)
    if type(GetNumAuctionItems) ~= "function" then return end
    local me = str(UnitName("player"))
    for i = 1, num((GetNumAuctionItems("list"))) or 0 do
      local _, _, count, _, _, _, _, _, _, buyout, _, _, _, owner, _, _, id = GetAuctionItemInfo("list", i)
      if type(id) == "number" and count == g.count and buyout == g.buyout and not (me and owner == me) then
        local _, suffix = itemOf(GetAuctionItemLink("list", i))
        if keyOf(id, suffix or 0) == lots.key then return i end
      end
    end
  end

  local function cancelGoods()
    if type(C_AuctionHouse) == "table" and type(C_AuctionHouse.CancelCommoditiesPurchase) == "function" then
      dbg("shopping: CancelCommoditiesPurchase().")
      pcall(C_AuctionHouse.CancelCommoditiesPurchase)
    end
  end

  -- Whatever the lots on show were waiting for is dropped, but for a
  -- purchase already sent: a question, a quote, a reading of lots.
  function letGo()
    if confirm then confirm:Hide() end
    if st.quoting then
      st.quoting, st.busy = nil, nil
      cancelGoods()
    end
    if st.reading then st.reading, st.busy = nil, nil end
    if st.busy == "lots" or st.busy == "check" then stopScan() end
  end

  -- Sends a purchase; false when the game blocked it (ADDON_ACTION_BLOCKED
  -- comes while the call runs). The game takes one only from a click, and
  -- stops counting the click once the button clicked is switched off or
  -- hidden. So whoever calls this changes nothing on screen before it.
  local BLOCKED = "The game blocked that purchase: buy it on the game's own tab. "
  local function purchase(send, ...)
    st.blocked = false
    send(...)
    return not st.blocked
  end

  -- A purchase for Forever's house, which answers with an event.
  local function startBuying(b, send, ...)
    b.key = lots.key
    st.buying, st.busy = b, "buying"
    if not purchase(send, ...) then return Shop.bought(BLOCKED) end
    if st.buying ~= b then return end      -- answered already
    setStatus(format("Buying %s %s...", commas(b.n), b.name))
    drawBuy()
    C_Timer.After(WAIT, function()
      if st.buying == b then Shop.bought("The auction house didn't answer. ") end
    end)
  end

  -- The answer: nothing for bought, or what went wrong. The lots are read
  -- again either way.
  function Shop.bought(wrong)
    local b = st.buying
    st.buying = nil
    if st.busy == "buying" then st.busy = nil end
    if not wrong then
      mailed[b.key] = (mailed[b.key] or 0) + b.n
      say("bought %s %s for %s.", commas(b.n), b.name, coins(b.cost))
    end
    if not page or not page:IsShown() then return end
    if st.view ~= "results" and b.key == lots.key and not st.busy then
      again(wrong, wrong ~= nil)
    else
      if wrong then setStatus(wrong) end
      drawBuy()
    end
  end

  local function ask(p)
    if not confirm then
      confirm = CreateFrame("Frame", "TuppenceBuy", UIParent, "BasicFrameTemplateWithInset")
      confirm:Hide()
      confirm:SetSize(340, 120)
      confirm:SetFrameStrata("FULLSCREEN_DIALOG")
      confirm:SetClampedToScreen(true)
      confirm:EnableMouse(true)
      tinsert(UISpecialFrames, "TuppenceBuy")   -- Escape says no
      if type(confirm.TitleText) == "table" then confirm.TitleText:SetText("Tuppence") end
      confirm.text = confirm:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
      confirm.text:SetPoint("TOP", 0, -40)
      confirm.text:SetWidth(310)
      confirm.ok = CreateFrame("Button", nil, confirm, "UIPanelButtonTemplate")
      confirm.ok:SetSize(100, 22)
      confirm.ok:SetPoint("BOTTOMRIGHT", confirm, "BOTTOM", -6, 14)
      confirm.ok:SetText("Buy")
      confirm.cancel = CreateFrame("Button", nil, confirm, "UIPanelButtonTemplate")
      confirm.cancel:SetSize(100, 22)
      confirm.cancel:SetPoint("BOTTOMLEFT", confirm, "BOTTOM", 6, 14)
      confirm.cancel:SetText("Cancel")
      confirm.cancel:SetScript("OnClick", function() confirm:Hide() end)
      -- Shut any other way than by Buy, the purchase is off.
      confirm:SetScript("OnHide", function()
        local was = st.pending
        st.pending = nil
        if was and was.goods then cancelGoods() end
        if page then drawBuy() end
      end)
      confirm.ok:SetScript("OnClick", function()
        local was = st.pending
        st.pending = nil
        if was then Shop.pay(was) end      -- before the question shuts: see purchase
        confirm:Hide()
      end)
    end
    st.pending = p
    confirm.text:SetText(format("Buy %s %s for %s?", commas(p.n), lots.name, coins(p.cost, true)))
    confirm:ClearAllPoints()
    confirm:SetPoint("CENTER", page, "CENTER", 0, 30)
    confirm:Show()
  end

  -- Called from the click on the question's Buy button.
  function Shop.pay(p)
    if p.goods then
      local id = lots.itemKey.itemID
      dbg("shopping: ConfirmCommoditiesPurchase(%d, %d).", id, p.n)
      startBuying({ goods = true, n = p.n, cost = p.cost, name = lots.name },
                  C_AuctionHouse.ConfirmCommoditiesPurchase, id, p.n)
    elseif game == "forever" then
      local aid = p.g.members[1].aid
      dbg("shopping: PlaceBid(%d, %d).", aid, p.cost)
      startBuying({ aid = aid, n = p.n, cost = p.cost, name = lots.name }, C_AuctionHouse.PlaceBid, aid, p.cost)
    else
      local i = held(p.g)
      if not i then return again("That lot has gone. ") end
      if not canPay(p.cost) then return end
      dbg("shopping: PlaceAuctionBid(list, %d, %d).", i, p.cost)
      if not purchase(PlaceAuctionBid, "list", i, p.cost) then return again(BLOCKED) end
      mailed[lots.key] = (mailed[lots.key] or 0) + p.n
      say("buyout sent for %s %s: %s.", commas(p.n), lots.name, coins(p.cost))
      again()
    end
  end

  -- How many the player typed, when that is a whole number of one or more.
  local function howMany()
    local n = tonumber(strtrim(page.many:GetText() or ""))
    if n and n >= 1 and n == math.floor(n) then return n end
  end

  -- What so many would cost going by the lines listed, cheapest first.
  local function estimate(n)
    local cost = 0
    for _, row in ipairs(lots.rows) do
      local take = math.min(n, row.qty)
      cost, n = cost + take * row.unit, n - take
      if n == 0 then break end
    end
    return cost
  end

  local function buyGoods()
    local n = howMany()
    if not n then
      setStatus("Say how many to buy.")
    elseif lots.total == 0 then
      setStatus("None are on sale to buy.")
    elseif n > lots.total then
      setStatus(lots.total == 1 and "Only 1 is on sale." or format("Only %s are on sale.", commas(lots.total)))
    elseif canPay(estimate(n)) then
      local id = lots.itemKey.itemID
      local q = { n = n }
      st.quoting, st.busy = q, "quote"
      dbg("shopping: StartCommoditiesPurchase(%d, %d).", id, n)
      if not purchase(C_AuctionHouse.StartCommoditiesPurchase, id, n) then
        st.quoting, st.busy = nil, nil
        setStatus(BLOCKED)
        return
      end
      if st.quoting ~= q then return end      -- answered already
      setStatus(format("Asking the house what %s cost...", commas(n)))
      drawBuy()
      C_Timer.After(WAIT, function()
        if st.quoting ~= q then return end
        st.quoting, st.busy = nil, nil
        cancelGoods()
        setStatus("The auction house didn't answer.")
        drawBuy()
      end)
    end
  end

  -- The house's price for the goods asked for: now the question can be put.
  local function quoted(total)
    total = num(total)
    local q = st.quoting
    if q then
      st.quoting, st.busy = nil, nil
      dbg("shopping: COMMODITY_PRICE_UPDATED: %s for %d.", total and coins(total, true) or "a hidden price", q.n)
      if not total then
        cancelGoods()
        setStatus("The house can't say what that many cost just now.")
        drawBuy()
        return
      end
      setStatus(lots.status or "")
      drawBuy()
      ask({ goods = true, n = q.n, cost = total })
    elseif st.pending and st.pending.goods and total then
      st.pending.cost = total     -- the price moved while the question was up
      confirm.text:SetText(format("Buy %s %s for %s?", commas(st.pending.n), lots.name, coins(total, true)))
    end
  end

  local function unquoted()
    if st.quoting then
      st.quoting, st.busy = nil, nil
    elseif st.pending and st.pending.goods then
      st.pending = nil
      confirm:Hide()
    else
      return
    end
    dbg("shopping: COMMODITY_PRICE_UNAVAILABLE.")
    cancelGoods()
    setStatus("The house can't sell that many right now.")
    drawBuy()
  end

  local function buyClick()
    if st.busy then return end
    if confirm then confirm:Hide() end
    if st.view == "goods" then return buyGoods() end
    local g = lots.chosen
    if st.view ~= "lots" or not g or not canPay(g.buyout) then return end
    local p = { g = g, n = g.count, cost = g.buyout }
    if game == "forever" or held(g) then return ask(p) end
    -- The game holds another page now: ask for the lot's own again.
    setStatus("Checking that lot is still there...")
    begin({ k = "shop", label = lots.name, lines = { { i = lots.key } } }, "check", {
      peek = g.members[1].page or 0,
      done = function()
        st.busy = nil
        if not held(g) then return again("That lot has gone. ") end
        setStatus(lots.status or "")
        drawBuy()
        ask(p)
      end,
      stopped = function(why)
        st.busy = nil
        setStatus(why and format("That lot couldn't be checked: %s.", why) or "The check was stopped.")
        draw()
      end,
    })
    drawBuy()
  end

  Shop.EVENTS = { "ITEM_SEARCH_RESULTS_UPDATED", "ITEM_SEARCH_RESULTS_ADDED", "COMMODITY_SEARCH_RESULTS_UPDATED",
                  "COMMODITY_SEARCH_RESULTS_ADDED", "COMMODITY_PRICE_UPDATED", "COMMODITY_PRICE_UNAVAILABLE",
                  "COMMODITY_PURCHASE_SUCCEEDED", "COMMODITY_PURCHASE_FAILED", "AUCTION_HOUSE_PURCHASE_COMPLETED",
                  "AUCTION_HOUSE_SHOW_ERROR", "ADDON_ACTION_BLOCKED" }
  for _, e in ipairs(Shop.EVENTS) do Shop.EVENTS[e] = true end

  -- Forever's answers. The game's own pages get the same events, so each is
  -- heeded only while the page waits for it.
  function Shop.event(event, a, b)
    local buy = st.buying
    if event == "ADDON_ACTION_BLOCKED" then
      if str(a) ~= "Tuppence" then return end
      st.blocked = true
      dbg("shopping: the game blocked %s.", str(b) or "?")
    elseif event == "ITEM_SEARCH_RESULTS_UPDATED" or event == "ITEM_SEARCH_RESULTS_ADDED" then
      heard(false, a, event)
    elseif event == "COMMODITY_SEARCH_RESULTS_UPDATED" or event == "COMMODITY_SEARCH_RESULTS_ADDED" then
      heard(true, a, event)
    elseif event == "COMMODITY_PRICE_UPDATED" then
      quoted(b)
    elseif event == "COMMODITY_PRICE_UNAVAILABLE" then
      unquoted()
    elseif not buy then
      return
    elseif event == "AUCTION_HOUSE_PURCHASE_COMPLETED" then
      if buy.aid and (num(a) == nil or num(a) == buy.aid) then
        dbg("shopping: AUCTION_HOUSE_PURCHASE_COMPLETED for auction %s.", tostring(num(a) or "?"))
        Shop.bought()
      end
    elseif event == "COMMODITY_PURCHASE_SUCCEEDED" then
      if buy.goods then
        dbg("shopping: COMMODITY_PURCHASE_SUCCEEDED.")
        Shop.bought()
      end
    elseif event == "COMMODITY_PURCHASE_FAILED" then
      if buy.goods then
        dbg("shopping: COMMODITY_PURCHASE_FAILED.")
        Shop.bought("The auction house refused that. ")
      end
    elseif event == "AUCTION_HOUSE_SHOW_ERROR" then
      dbg("shopping: AUCTION_HOUSE_SHOW_ERROR %s.", tostring(num(a) or "?"))
      Shop.bought("The auction house refused that. ")
    end
  end

  -- Drawing ----------------------------------------------------------------
  local function paint(cell, text, colour)
    cell:SetText(text or "")
    cell:SetTextColor(colour[1], colour[2], colour[3])
  end

  -- A result: its name, how many are on sale here, and a price for each
  -- house. This house's is what the search just read; the others' are the
  -- saved ones, grey when old.
  local function drawResult(row, rec)
    local cells = row.cells
    if rec.words then
      paint(cells[1], rec.name, DIM)
      paint(cells[2], "none", DIM)
      for i = 3, 5 do paint(cells[i], "", DIM) end
      return
    end
    local c = type(ITEM_QUALITY_COLORS) == "table" and ITEM_QUALITY_COLORS[rec.quality]
    cells[1]:SetText(rec.name)
    if c then cells[1]:SetTextColor(c.r, c.g, c.b) else cells[1]:SetTextColor(1, 1, 1) end
    paint(cells[2], rec.qty and commas(rec.qty) or rec.enough and "-" or "none", rec.qty and WHITE or DIM)
    local need = toBuy(rec.key)
    paint(row.need, need and commas(need), need and need > 0 and WHITE or DIM)
    for i, m in ipairs(MARKETS) do
      local price, old = nil, false
      if m == results.market then
        price = rec.qty and rec.price
      elseif here[m] then
        price = here[m].p[rec.key]
        old = isOld(num(here[m].t and here[m].t[rec.key]) or here[m].at)
      end
      paint(cells[i + 2], price and coins(price, true) or "-", (not price or old) and DIM or WHITE)
    end
  end

  function drawBuy()
    if not page then return end
    local text, can = "Buy", false
    if st.view == "lots" then
      local g = lots.chosen
      if g then text, can = format("Buy %s for %s", commas(g.count), coins(g.buyout, true)), true end
    elseif st.view == "goods" then
      local n = howMany()
      if n and n <= lots.total then text = format("Buy %s for about %s", commas(n), coins(estimate(n), true)) end
      can = true
    end
    page.buy:SetText(text)
    page.buy:SetEnabled(can and st.busy == nil)
  end

  -- What the rest of a recipe list would cost.
  local function wholeCost()
    local cost, gone = 0, false
    for _, rec in ipairs(results.rows) do
      local need = toBuy(rec.key)
      if need > 0 and rec.qty and rec.price then
        cost = cost + need * rec.price
      elseif need > 0 then
        gone = true
      end
    end
    if cost == 0 then return "" end
    return format(gone and "About %s for what is on sale, at its lowest prices."
                  or "About %s for all of it, at the lowest prices.", coins(cost, true))
  end

  local function drawTable()
    local view = st.view
    local list = view == "results" and results or lots
    local items = list.rows
    list.offset = math.max(0, math.min(list.offset, #items - ROWS))
    for i, head in ipairs(page.headers) do
      if view ~= "results" then
        head:SetText(HEADS[view][i])
      elseif i > 2 then
        head:SetText(COLOR[MARKETS[i - 2]] .. LABEL[MARKETS[i - 2]] .. "|r")
      else
        head:SetText(i == 1 and "Item" or "On sale")
      end
    end
    local withNeed = view == "results" and results.need ~= nil
    page.needHead:SetText(withNeed and "To buy" or "")
    local many = view == "goods" and howMany() or 0
    for i, row in ipairs(page.rows) do
      local rec = items[list.offset + i]
      row.rec, row.on = rec or NOTHING, false
      if not rec then
        row:Hide()
      else
        row.cells[1]:SetWidth((withNeed and NEED_X or COLUMNS[1].width) - 8)
        row.need:SetText("")
        if view == "results" then
          drawResult(row, rec)
        elseif view == "lots" then
          paint(row.cells[1], format("%s of %s", plural(#rec.members, "lot", "lots"), commas(rec.count)), WHITE)
          paint(row.cells[2], "", WHITE)
          paint(row.cells[3], coins(math.max(1, math.floor(rec.buyout / rec.count)), true), WHITE)
          paint(row.cells[4], coins(rec.buyout, true), WHITE)
          paint(row.cells[5], "", WHITE)
          row.on = rec == lots.chosen
        else
          paint(row.cells[1], commas(rec.qty), WHITE)
          paint(row.cells[2], "", WHITE)
          paint(row.cells[3], coins(rec.unit, true), WHITE)
          paint(row.cells[4], coins(rec.cost, true), WHITE)
          paint(row.cells[5], "", WHITE)
          row.on = rec.upTo - rec.qty < many   -- a line the purchase would take from
        end
        row.mark:SetShown(row.on)
        row:Show()
      end
    end
    local range = ""
    if #items > ROWS then
      range = format("%d to %d of %d. ", list.offset + 1, math.min(#items, list.offset + ROWS), #items)
    end
    page.note:SetText(range .. (withNeed and wholeCost() or list.note))
    page.back:SetShown(view ~= "results")
    page.buy:SetShown(view ~= "results")
    page.many:SetShown(view == "goods")
    page.manyLabel:SetShown(view == "goods")
    drawBuy()
  end

  -- The Recent tab: the searches, and a line to forget them all.
  local function recentEntries()
    local e = {}
    for _, words in ipairs(db.recent) do e[#e + 1] = { text = words, recent = words } end
    if #e == 0 then return { { text = "Nothing searched for yet.", dim = true } } end
    e[#e + 1] = { text = "Clear recent", clear = true }
    return e
  end

  -- The list at the left: on the Lists tab the shopping lists, the player's
  -- item lists, and under them what the picked one holds.
  function drawSide()
    local recent = db.shopTab == "recent"
    for _, b in ipairs({ page.tabLists, page.tabRecent }) do
      b.on = (b == page.tabRecent) == recent
      if b.on then b:LockHighlight() else b:UnlockHighlight() end
    end
    page.add:SetShown(not recent)
    page.addLabel:SetShown(not recent)
    local picked, e = st.picked, { { text = "Shopping lists", header = true } }
    local function those(ofRecipes)
      for _, list in ipairs(db.shop) do
        if (list.recipes ~= nil) == ofRecipes then e[#e + 1] = { text = list.name, shop = list } end
      end
    end
    those(false)
    e[#e + 1] = { text = "+ New list...", new = true }
    e[#e + 1] = { text = "Recipe lists", header = true }
    those(true)
    e[#e + 1] = { text = "+ New recipe list...", new = true, ofRecipes = true }
    e[#e + 1] = { text = "Your item lists", header = true }
    e[#e + 1] = { text = Lists.label("fav"), list = "fav" }
    e[#e + 1] = { text = Lists.label("watch"), list = "watch" }
    for _, g in ipairs(db.groups) do e[#e + 1] = { text = g.name, list = "g:" .. g.name } end
    if picked and picked.list and not Lists.items(picked.list) then
      st.picked, picked = nil, nil       -- a group that was deleted since
    end
    if picked and picked.shop then
      e[#e + 1] = { text = "In " .. picked.shop.name, header = true }
      for i, line in ipairs(picked.shop.lines) do
        e[#e + 1] = { text = line.w or Lists.nameOf(line.i), line = line, at = i }
      end
      for i, r in ipairs(picked.shop.recipes or NOTHING) do
        e[#e + 1] = { text = format("%dx %s", r.n, r.name), recipe = r, at = i }
      end
    elseif picked then
      local lines = {}
      for key in pairs(Lists.items(picked.list)) do lines[#lines + 1] = { text = Lists.nameOf(key), line = { i = key } } end
      table.sort(lines, function(a, b)
        if a.text ~= b.text then return a.text < b.text end
        return tostring(a.line.i) < tostring(b.line.i)
      end)
      e[#e + 1] = { text = "In " .. Lists.label(picked.list), header = true }
      for _, line in ipairs(lines) do e[#e + 1] = line end
    end
    if recent then e = recentEntries() end
    side.entries = e
    side.offset = math.max(0, math.min(side.offset, #e - SIDE_ROWS))
    for i, row in ipairs(side.rows) do
      local entry = e[side.offset + i]
      row.entry, row.on = entry or NOTHING, false
      if not entry then
        row:Hide()
      else
        row.label:SetText(entry.header and ("|cffffd100" .. entry.text .. "|r") or entry.text)
        if entry.dim then row.label:SetTextColor(DIM[1], DIM[2], DIM[3]) else row.label:SetTextColor(1, 1, 1) end
        row.label:ClearAllPoints()
        row.label:SetPoint("LEFT", (entry.line or entry.recipe) and 14 or 4, 0)
        row.label:SetWidth(SIDE_WIDTH - (entry.recipe and 52 or 18))
        row.less:SetShown(entry.recipe ~= nil)
        row.plus:SetShown(entry.recipe ~= nil)
        row.on = picked ~= nil and ((entry.shop ~= nil and entry.shop == picked.shop)
                                    or (entry.list ~= nil and entry.list == picked.list))
        row.mark:SetShown(row.on)
        row:SetEnabled(not entry.header and not entry.dim)
        row:Show()
      end
    end
    page.more:SetShown(side.offset + SIDE_ROWS < #e)
  end

  function draw()
    if not page then return end
    drawSide()
    drawTable()
  end

  -- Clicks -----------------------------------------------------------------
  local function lineLabel(line)
    if line.w then return '"' .. line.w .. '"' end
    return Lists.nameOf(line.i)
  end

  -- A line onto a shopping list, saying how that went. True when it went on.
  local function put(list, line, label)
    if Shop.has(list, line) then
      setStatus(format("%s is already on %s.", label, list.name))
      return false
    end
    local added, why = Shop.add(list, line)
    if not added then
      setStatus(capital(why))
      return false
    end
    setStatus(format("%s is on %s now.", label, list.name))
    drawSide()
    return true
  end

  -- A recent search: the left button searches again, the right one offers
  -- to put it on a shopping list or forget it.
  local function recentClick(row, words, button)
    if button ~= "RightButton" then
      page.search:SetText(words)
      return searchWords()
    end
    local entries = { { text = words, title = true } }
    for _, list in ipairs(db.shop) do
      if not list.recipes then
        entries[#entries + 1] = { text = "Add to " .. list.name, fn = function() put(list, { w = words }, words) end }
      end
    end
    entries[#entries + 1] = { text = "Add to a new list...", fn = function()
      askName("A name for the shopping list", function(name)
        local list, why = Shop.newList(name)
        if not list then return why end
        st.picked = { shop = list }
        put(list, { w = words }, words)
      end, page)
    end }
    entries[#entries + 1] = { text = "Forget this one", fn = function()
      forget(words)
      drawSide()
    end }
    showMenu(row, entries)
  end

  local function sideClick(row, button)
    local e = row.entry
    if e == NOTHING or e.header or e.dim then return end
    if e.recent then return recentClick(row, e.recent, button) end
    if e.clear then
      if button == "RightButton" then return end
      wipe(db.recent)
      setStatus("Recent searches cleared.")
      return drawSide()
    end
    if e.new then
      askName(e.ofRecipes and "A name for the recipe list" or "A name for the shopping list", function(name)
        local list, why = Shop.newList(name, e.ofRecipes)
        if not list then return why end
        st.picked = { shop = list }
        if list.recipes then setStatus(Shop.recipesOnly(list)) end
        drawSide()
      end, page)
    elseif e.recipe then
      if button ~= "RightButton" then return searchRecipes(e.recipe.name, { e.recipe }) end
      local list = st.picked.shop
      showMenu(row, { { text = e.text, title = true },
                      { text = "Take off the list", fn = function()
                        if list.recipes[e.at] == e.recipe then tremove(list.recipes, e.at) end
                        Shop.refresh()
                      end } })
    elseif e.line then
      if button ~= "RightButton" then
        if linkClick(e.line.i) then return end
        runSearch({ k = "shop", label = lineLabel(e.line), lines = { e.line } })
      elseif e.at and st.picked and st.picked.shop then
        local list = st.picked.shop
        showMenu(row, { { text = e.text, title = true },
                        { text = "Take off the list", fn = function()
                          if list.lines[e.at] == e.line then tremove(list.lines, e.at) end
                          drawSide()
                        end } })
      end
    elseif button == "RightButton" then
      if e.shop then
        showMenu(row, { { text = e.text, title = true },
                        { text = "Delete this list", fn = function()
                          Shop.dropList(e.shop)
                          drawSide()
                        end } })
      end
    else
      st.picked = e.shop and { shop = e.shop } or { list = e.list }
      side.offset = 0
      drawSide()
    end
  end

  -- The - and + beside a recipe: how often it is made.
  local function timesClick(b)
    local r = b:GetParent().entry.recipe
    if not r then return end
    r.n = math.max(1, math.min(MOST_TIMES, r.n + b.by))
    Shop.refresh()
  end

  -- Words typed into the box under the list, or an item's link put there.
  local function addLine(text)
    local list = st.picked and st.picked.shop
    if not list then
      setStatus("Pick one of your shopping lists first, or make one.")
      return false
    elseif list.recipes then
      setStatus(Shop.recipesOnly(list))
      return false
    end
    local line, label
    local id, suffix = itemOf(text)
    if id then
      line = { i = keyOf(id, suffix or 0) }
      label = Lists.nameOf(line.i)
    else
      local words, why = Shop.words(text)
      if not words then
        setStatus(why or "Type some words to add, or use /tuppence shop with a shift-clicked item.")
        return false
      end
      line, label = { w = words }, words
    end
    return put(list, line, label)
  end

  local function rowClick(row)
    local rec = row.rec
    if rec == NOTHING then return end
    if linkClick(st.view == "results" and rec.key or st.view ~= "results" and lots.key) or st.busy then return end
    if st.view == "results" then
      if rec.words then return end
      if rec.enough then
        setStatus(toBuy(rec.key) == 0 and format("You have all the %s you need: it wasn't looked for.", rec.name)
                  or format("%s wasn't looked for yet: press Search the list again.", rec.name))
        return
      end
      if not rec.qty then
        setStatus(format("%s isn't on sale here.", rec.name))
        return
      end
      readLots(rec)
    elseif st.view == "lots" then
      if confirm then confirm:Hide() end
      lots.chosen = rec
      setStatus(lots.status or "")
      drawTable()
    else
      if confirm then confirm:Hide() end
      page.many:SetText(tostring(rec.upTo))
      drawTable()
    end
  end

  local function goBack()
    letGo()
    st.view, lots.rows, lots.chosen = "results", {}, nil
    setStatus(results.status or START)
    draw()
  end

  -- The page ---------------------------------------------------------------
  local function hint(frame, ...)
    local lines = { ... }
    frame:HookScript("OnEnter", function(self)
      GameTooltip:SetOwner(self, "ANCHOR_TOP")
      for i, line in ipairs(lines) do
        if i == 1 then GameTooltip:AddLine(line) else GameTooltip:AddLine(line, 1, 1, 1, true) end
      end
      GameTooltip:Show()
    end)
    frame:HookScript("OnLeave", function() GameTooltip:Hide() end)
  end

  local function backdrop(frame)
    local bg = frame:CreateTexture(nil, "BACKGROUND")
    bg:SetAllPoints()
    bg:SetColorTexture(0.05, 0.05, 0.06, 1)
  end

  local function button(parent, text, width)
    local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
    b:SetSize(width, 22)
    b:SetText(text)
    return b
  end

  local function editBox(parent, width, letters)
    local b = CreateFrame("EditBox", nil, parent, "InputBoxTemplate")
    b:SetSize(width, 20)
    b:SetAutoFocus(false)
    b:SetMaxLetters(letters)
    b:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    return b
  end

  local function buildBand(inset)
    local band = CreateFrame("Frame", nil, page)
    band:SetPoint("BOTTOMLEFT", page, "TOPLEFT", inset.bandX - inset.left, 0)
    band:SetPoint("BOTTOMRIGHT", page, "TOPRIGHT", 0, 0)
    band:SetHeight(inset.bandY - inset.top)
    band:EnableMouse(true)
    backdrop(band)
    page.search = editBox(band, 240, 120)
    page.search:SetPoint("LEFT", 14, 0)
    page.search:SetScript("OnEnterPressed", function(self)
      self:ClearFocus()
      searchWords()
    end)
    hint(page.search, "Search", "Type part of a name and press Enter. Every item with it in its name is listed.")
    page.go = button(band, "Search", 80)
    page.go:SetPoint("LEFT", page.search, "RIGHT", 8, 0)
    page.go:SetScript("OnClick", searchWords)
    page.goList = button(band, "Search the list", 130)
    page.goList:SetPoint("LEFT", page.go, "RIGHT", 8, 0)
    page.goList:SetScript("OnClick", searchList)
    hint(page.goList, "Search the list", "Looks for every line of the list picked at the left, one after another.",
         "For a recipe list, that is the materials you don't have enough of in your bags and bank.")
  end

  local function pickTab(which)
    db.shopTab, side.offset = which, 0
    drawSide()
  end

  local function buildSide()
    page.tabLists = button(page, "Lists", 83)
    page.tabLists:SetPoint("TOPLEFT", 6, -6)
    page.tabLists:SetScript("OnClick", function() pickTab("lists") end)
    hint(page.tabLists, "Lists", "Your shopping lists, recipe lists, favourites, watch list and groups.")
    page.tabRecent = button(page, "Recent", 83)
    page.tabRecent:SetPoint("LEFT", page.tabLists, "RIGHT", 4, 0)
    page.tabRecent:SetScript("OnClick", function() pickTab("recent") end)
    hint(page.tabRecent, "Recent", format("Your last %d searches from the box above. Click one to search again.", MOST_RECENT),
         "Right-click one to put it on a shopping list, or to forget it.")
    local frame = CreateFrame("Frame", nil, page)
    frame:SetPoint("TOPLEFT", 6, -SIDE_TOP)
    frame:SetSize(SIDE_WIDTH, SIDE_ROWS * SIDE_HEIGHT)
    frame:EnableMouseWheel(true)
    frame:SetScript("OnMouseWheel", function(_, delta)
      side.offset = side.offset - delta * WHEEL_STEP
      drawSide()
    end)
    page.side, side.frame = side, frame
    for i = 1, SIDE_ROWS do
      local row = CreateFrame("Button", nil, frame)
      row:SetSize(SIDE_WIDTH, SIDE_HEIGHT)
      row:SetPoint("TOPLEFT", 0, -(i - 1) * SIDE_HEIGHT)
      row:RegisterForClicks("LeftButtonUp", "RightButtonUp")
      row:SetHighlightTexture(HIGHLIGHT, "ADD")
      row.mark = row:CreateTexture(nil, "BACKGROUND")
      row.mark:SetAllPoints()
      row.mark:SetColorTexture(1, 0.82, 0, 0.18)
      row.label = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      row.label:SetWidth(SIDE_WIDTH - 18)
      row.label:SetJustifyH("LEFT")
      row.label:SetWordWrap(false)
      row.less, row.plus = CreateFrame("Button", nil, row), CreateFrame("Button", nil, row)
      for n, b in ipairs({ row.less, row.plus }) do
        b:SetSize(16, SIDE_HEIGHT)
        b:SetPoint("RIGHT", n == 1 and -17 or 0, 0)
        b:SetHighlightTexture(HIGHLIGHT, "ADD")
        local sign = b:CreateFontString(nil, "ARTWORK", "GameFontNormal")
        sign:SetPoint("CENTER")
        sign:SetText(n == 1 and "-" or "+")
        b.by = n == 1 and -1 or 1
        b:SetScript("OnClick", timesClick)
        b:Hide()
      end
      row.entry, row.on = NOTHING, false
      row:SetScript("OnClick", sideClick)
      row:Hide()
      side.rows[i] = row
    end
    page.more = page:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    page.more:SetPoint("TOPLEFT", frame, "BOTTOMLEFT", 4, -2)
    page.more:SetText("More below: turn the mouse wheel.")
    page.more:Hide()
    local label = page:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    label:SetPoint("TOPLEFT", frame, "BOTTOMLEFT", 4, -18)
    label:SetText("Add to the picked list")
    page.addLabel = label
    page.add = editBox(page, SIDE_WIDTH - 10, 200)
    page.add:SetPoint("TOPLEFT", label, "BOTTOMLEFT", 4, -4)
    page.add:SetScript("OnEnterPressed", function(self)
      if addLine(self:GetText() or "") then self:SetText("") end
    end)
    hint(page.add, "Add to the picked list",
         "Type words to search names for and press Enter.",
         "For one exact item, click here and then shift-click the item, or use /tuppence shop with the list's name "
         .. "and a shift-clicked item.")
  end

  local function buildTable()
    page.status = page:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    page.status:SetPoint("TOPLEFT", TABLE_X, -6)
    page.status:SetSize(TABLE_WIDTH, 26)       -- two lines at the most
    page.status:SetJustifyH("LEFT")
    page.status:SetJustifyV("TOP")
    page.headers = {}
    for i, column in ipairs(COLUMNS) do
      local head = page:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
      head:SetPoint("TOPLEFT", TABLE_X + column.x + 4, -36)
      head:SetWidth(column.width - 8)
      head:SetJustifyH(column.align or "LEFT")
      page.headers[i] = head
    end
    page.needHead = page:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    page.needHead:SetPoint("TOPLEFT", TABLE_X + NEED_X + 4, -36)
    page.needHead:SetWidth(NEED_WIDTH - 8)
    page.needHead:SetJustifyH("RIGHT")
    local frame = CreateFrame("Frame", nil, page)
    frame:SetPoint("TOPLEFT", TABLE_X, -52)
    frame:SetSize(TABLE_WIDTH, ROWS * ROW_HEIGHT)
    frame:EnableMouseWheel(true)
    frame:SetScript("OnMouseWheel", function(_, delta)
      local list = st.view == "results" and results or lots
      list.offset = list.offset - delta * WHEEL_STEP
      drawTable()
    end)
    page.table, page.rows = frame, {}
    for i = 1, ROWS do
      local row = CreateFrame("Button", nil, frame)
      row:SetSize(TABLE_WIDTH, ROW_HEIGHT)
      row:SetPoint("TOPLEFT", 0, -(i - 1) * ROW_HEIGHT)
      row:SetHighlightTexture(HIGHLIGHT, "ADD")
      if i % 2 == 0 then
        local stripe = row:CreateTexture(nil, "BACKGROUND")
        stripe:SetAllPoints()
        stripe:SetColorTexture(1, 1, 1, 0.04)
      end
      row.mark = row:CreateTexture(nil, "BORDER")
      row.mark:SetAllPoints()
      row.mark:SetColorTexture(1, 0.82, 0, 0.18)
      row.cells = {}
      for n, column in ipairs(COLUMNS) do
        local cell = row:CreateFontString(nil, "ARTWORK", n == 1 and "GameFontHighlight" or "GameFontHighlightSmall")
        cell:SetPoint("LEFT", column.x + 4, 0)
        cell:SetWidth(column.width - 8)
        cell:SetJustifyH(column.align or "LEFT")
        cell:SetWordWrap(false)
        row.cells[n] = cell
      end
      row.need = row:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
      row.need:SetPoint("LEFT", NEED_X + 4, 0)
      row.need:SetWidth(NEED_WIDTH - 8)
      row.need:SetJustifyH("RIGHT")
      row.rec, row.on = NOTHING, false
      row:SetScript("OnClick", rowClick)
      -- A result has its item's own tooltip, which carries the three price lines.
      row:SetScript("OnEnter", function(self)
        if st.view ~= "results" or self.rec == NOTHING or not self.rec.key then return end
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        pcall(GameTooltip.SetHyperlink, GameTooltip, itemString(self.rec.key))
        local need, sent = results.need and results.need[self.rec.key], mailed[self.rec.key]
        if not need then return end
        GameTooltip:AddLine(format("The recipes take %s. You have %s%s.", commas(need), commas(owned(self.rec.key)),
                                   sent and format(", and %s you bought are in the mail", commas(sent)) or ""), 1, 1, 1, true)
        GameTooltip:Show()
      end)
      row:SetScript("OnLeave", function() GameTooltip:Hide() end)
      row:Hide()
      page.rows[i] = row
    end
    page.note = page:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    page.note:SetPoint("TOPLEFT", frame, "BOTTOMLEFT", 4, -12)
    page.note:SetWidth(TABLE_WIDTH - 330)
    page.note:SetJustifyH("LEFT")
    page.buy = button(page, "Buy", 190)
    page.buy:SetPoint("TOPRIGHT", frame, "BOTTOMRIGHT", 0, -8)
    page.buy:SetScript("OnClick", buyClick)
    page.many = editBox(page, 56, 7)
    page.many:SetPoint("RIGHT", page.buy, "LEFT", -8, 0)
    page.many:SetScript("OnTextChanged", function()
      if confirm and st.pending then confirm:Hide() end
      drawTable()
    end)
    page.many:SetScript("OnEnterPressed", function(self) self:ClearFocus() end)
    page.manyLabel = page:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    page.manyLabel:SetPoint("RIGHT", page.many, "LEFT", -10, 0)
    page.manyLabel:SetText("How many")
    page.back = button(page, "Back", 60)
    page.back:SetPoint("RIGHT", page.buy, "LEFT", -140, 0)
    page.back:SetScript("OnClick", goBack)
  end

  local function build(parent)
    local inset = INSETS[game]
    if game == "forever" then ROWS, SIDE_ROWS = 17, 19 end
    page = CreateFrame("Frame", "TuppenceShopping", parent)
    page:Hide()
    page:SetPoint("TOPLEFT", parent, "TOPLEFT", inset.left, inset.top)
    page:SetPoint("BOTTOMRIGHT", parent, "BOTTOMRIGHT", inset.right, inset.bottom)
    -- Over everything of the game's inside its window, whatever level that is on.
    page:SetFrameLevel((num(parent:GetFrameLevel()) or 1) + 100)
    page:EnableMouse(true)
    backdrop(page)
    buildBand(inset)
    buildSide()
    buildTable()
    dbg("shopping: the page is on a window %s wide and %s high, %d and %d in from its top left.",
        tostring(num(parent:GetWidth()) or "?"), tostring(num(parent:GetHeight()) or "?"), inset.left, -inset.top)
    -- A shift-clicked item goes onto the picked list while the box under it
    -- has the cursor. Otherwise its name goes into the search box, as the
    -- game does with its own, unless a chat box is open: then it went there.
    local function caught(link)
      if not page:IsShown() or not itemOf(link) then return end
      if page.add:HasFocus() == true then
        addLine(link)
      elseif page.search:HasFocus() == true
             or not (type(ChatFrameUtil) == "table" and ChatFrameUtil.GetActiveWindow and ChatFrameUtil.GetActiveWindow()) then
        local name = str(link:match("%[(.-)%]"))
        if name then page.search:SetText(name) end
      end
    end
    -- Both games' windows call ChatFrameUtil.InsertLink. ChatEdit_InsertLink
    -- is an old copy of it, and a hook on that hears none of them.
    local hooks, why
    if type(ChatFrameUtil) == "table" and type(ChatFrameUtil.InsertLink) == "function" then
      hooks, why = pcall(hooksecurefunc, ChatFrameUtil, "InsertLink", caught)
    else
      hooks, why = pcall(hooksecurefunc, "ChatEdit_InsertLink", caught)
    end
    if not hooks then dbg("shopping: shift-clicked items can't be caught here: %s", tostring(why)) end
  end

  -- The tab ----------------------------------------------------------------
  -- The game's own tabs on its auction window, in order.
  local function gameTabs(parent)
    local tabs = {}
    if game == "forever" then
      for _, t in ipairs(type(parent.Tabs) == "table" and parent.Tabs or NOTHING) do tabs[#tabs + 1] = t end
    else
      while type(_G["AuctionFrameTab" .. (#tabs + 1)]) == "table" do tabs[#tabs + 1] = _G["AuctionFrameTab" .. (#tabs + 1)] end
    end
    return tabs
  end

  -- The tab of the page the game is on: the one it says, or the one that
  -- can't be clicked (a picked tab is switched off).
  local function pickedTab(parent)
    local tabs = gameTabs(parent)
    local asked, i = pcall(PanelTemplates_GetSelectedTab, parent)
    if asked and num(i) and tabs[i] then return tabs[i] end
    for _, t in ipairs(tabs) do
      if t ~= tab and t:IsEnabled() == false then return t end
    end
  end

  function shut()
    if not page or not page:IsShown() then return end
    if TuppenceMenu then TuppenceMenu:Hide() end
    letGo()
    if st.busy == "search" then stopScan() end
    page:Hide()
    if tabbed then
      pcall(PanelTemplates_DeselectTab, tab)
      local at = pickedTab(page:GetParent())
      if at then pcall(PanelTemplates_SelectTab, at) end
    end
  end

  local function open()
    local parent = auctionWindow()
    if type(parent) ~= "table" then
      say("the game's auction window isn't there to put the shopping page on.")
      return
    end
    if not page then build(parent) end
    -- Any tab of the game's shuts the page, the one it is on included.
    for _, t in ipairs(gameTabs(parent)) do
      if t ~= tab and not hooked[t] then
        hooked[t] = true
        pcall(t.HookScript, t, "OnClick", shut)
      end
    end
    if tabbed then
      local at = pickedTab(parent)
      if at then pcall(PanelTemplates_DeselectTab, at) end
      pcall(PanelTemplates_SelectTab, tab)
    end
    if st.fresh then st.fresh, st.status = false, START end
    setStatus(st.status)
    page:Show()
    draw()
  end

  function Shop.toggle()
    if not atAuctionHouse() then
      say("open an auction house first.")
    elseif page and page:IsShown() then
      shut()
    else
      open()
    end
  end

  -- Our button on the auction window, made the first time the window is there.
  function Shop.ensureTab()
    if tab then return end
    local parent = auctionWindow()
    if type(parent) ~= "table" then return end
    local tabs = gameTabs(parent)
    local last = tabs[#tabs]
    for _, template in ipairs(last and TEMPLATES[game] or NOTHING) do
      local made, b = pcall(CreateFrame, "Button", "TuppenceShoppingTab", parent, template)
      if made and type(b) == "table" then
        tab, tabbed = b, true
        dbg("shopping: the tab is made from %s and put after the game's %d.", template, #tabs)
        break
      end
      dbg("no tab from %s: %s", template, tostring(b))
    end
    if tabbed then
      tab:SetText("Shopping")
      tab:ClearAllPoints()
      -- As far apart as the game's own. Forever's XML says -15, but the
      -- game moves its tabs to 3 as the window loads (PanelTemplates_AnchorTabs).
      tab:SetPoint("TOPLEFT", last, "TOPRIGHT", game == "forever" and 3 or -8, 0)
      pcall(PanelTemplates_TabResize, tab, 0)
      pcall(PanelTemplates_DeselectTab, tab)
      tab:SetScript("OnClick", open)
    else
      local made, b = pcall(CreateFrame, "Button", "TuppenceShoppingTab", parent, "UIPanelButtonTemplate")
      if not made or type(b) ~= "table" then
        dbg("couldn't make the Shopping button: %s. /tuppence shop still works.", tostring(b))
        return
      end
      tab = b
      tab:SetSize(90, 22)
      tab:SetText("Shopping")
      if quickButton or scanButton then
        tab:SetPoint("RIGHT", quickButton or scanButton, "LEFT", -4, 0)
      else
        tab:SetPoint("BOTTOMRIGHT", parent, "TOPRIGHT", -4, 2)
      end
      tab:SetScript("OnClick", Shop.toggle)
    end
    hint(tab, "Tuppence", "Shopping lists: search this auction house for what is on one, see each item's lots "
                          .. "beside the other houses' prices, and buy.")
  end

  -- The auction window has closed: the page with it, and what it showed.
  function Shop.closed()
    shut()
    st.view, st.busy, st.pending, st.reading, st.quoting, st.fresh = "results", nil, nil, nil, nil, true
    results.rows, results.offset, results.note, results.status = {}, 0, "", nil
    results.of, results.need = nil, nil
    lots.rows, lots.offset, lots.note, lots.chosen, lots.status = {}, 0, "", nil, nil
  end
end

---------------------------------------------------------------------------
-- Recipes, from the profession windows
---------------------------------------------------------------------------
-- A button on the game's profession window puts the recipe picked there on
-- a recipe list. Each way of reading a window gives the recipe's name, how
-- many materials it has, a function that gives one's item number and how
-- many it takes, and what the profession is called. No name: no recipe is
-- picked.
do
  -- Classic Era: one window for enchanting, one for the rest.
  local function readTrade()
    local at = num(GetTradeSkillSelectionIndex()) or 0
    if at < 1 then return end
    local name, kind = GetTradeSkillInfo(at)
    if kind == "header" then return end
    return str(name), num(GetTradeSkillNumReagents(at)) or 0, function(i)
      local _, _, n = GetTradeSkillReagentInfo(at, i)
      return (itemOf(GetTradeSkillReagentItemLink(at, i))), num(n)
    end, str((GetTradeSkillLine()))
  end

  local function readCraft()
    local at = num(GetCraftSelectionIndex()) or 0
    if at < 1 then return end
    local name, _, kind = GetCraftInfo(at)
    if kind == "header" then return end
    return str(name), num(GetCraftNumReagents(at)) or 0, function(i)
      local _, _, n = GetCraftReagentInfo(at, i)
      return (itemOf(GetCraftReagentItemLink(at, i))), num(n)
    end, str((GetCraftDisplaySkillLine()))
  end

  -- Forever: what can be left out of a recipe isn't counted.
  local function readForever()
    local info = ProfessionsFrame.CraftingPage.SchematicForm:GetRecipeInfo()
    if type(info) ~= "table" or not num(info.recipeID) then return end
    local slots = {}
    for _, slot in ipairs(C_TradeSkillUI.GetRecipeSchematic(info.recipeID, false).reagentSlotSchematics) do
      if slot.required == true then slots[#slots + 1] = slot end
    end
    local line = C_TradeSkillUI.GetBaseProfessionInfo()
    return str(info.name), #slots, function(i)
      local first = slots[i].reagents[1]
      return first and num(first.itemID), num(slots[i].quantityRequired)
    end, type(line) == "table" and str(line.professionName)
  end

  -- The windows: the button's own name, what it is a child of and what it
  -- is put on, how far in from the top right, and how the window is read.
  -- It sits above the window, so it covers nothing there. Worked out from
  -- Blizzard's layout files, not yet seen in game.
  local WINDOWS = {
    { name = "TuppenceRecipeTrade", x = -36, y = -12, read = readTrade,
      on = function() return TradeSkillFrame, TradeSkillFrame end },
    { name = "TuppenceRecipeCraft", x = -36, y = -12, read = readCraft,
      on = function() return CraftFrame, CraftFrame end },
    { name = "TuppenceRecipeForever", x = -4, y = 2, read = readForever,
      on = function() return type(ProfessionsFrame) == "table" and ProfessionsFrame.CraftingPage, ProfessionsFrame end },
  }

  -- The recipe picked in a window and its profession, or nil and why not.
  local function recipeFrom(read)
    local name, count, mat, profession = read()
    if not name then return nil, "pick a recipe in the window first." end
    local mats, byKey = {}, {}
    for i = 1, count do
      local id, n = mat(i)
      if not id or not n or n < 1 then
        return nil, format("the game hasn't loaded what %s takes yet. Try again in a moment.", name)
      end
      if byKey[id] then
        byKey[id].n = byKey[id].n + n
      else
        byKey[id] = { i = id, n = n }
        mats[#mats + 1] = byKey[id]
      end
    end
    if #mats == 0 then return nil, format("%s takes no materials.", name) end
    return { name = name, mats = mats }, profession
  end

  local function put(recipe, list)
    local n, why = Shop.addRecipe(list, recipe)
    if not n then
      say("%s", why)
    elseif n == 1 then
      say("%s is on %s now.", recipe.name, list.name)
    else
      say("%s has %s %d times now.", list.name, recipe.name, n)
    end
  end

  local function click(b)
    local worked, recipe, other = pcall(recipeFrom, b.read)
    if not worked then
      dbg("the recipe couldn't be read: %s", tostring(recipe))
      say("this profession window is one Tuppence can't read.")
      return
    elseif not recipe then
      say("%s", other)
      return
    end
    local entries = { { text = recipe.name, title = true } }
    for _, list in ipairs(db.shop) do
      if list.recipes then
        entries[#entries + 1] = { text = "Add to " .. list.name, fn = function() put(recipe, list) end }
      end
    end
    if other and not Lists.badName(other, "recipe list") and not Shop.list(other) then
      entries[#entries + 1] = { text = "New list: " .. other, fn = function() put(recipe, Shop.newList(other, true)) end }
    end
    entries[#entries + 1] = { text = "New recipe list...", fn = function()
      askName("A name for the recipe list", function(name)
        local list, why = Shop.newList(name, true)
        if not list then return why end
        put(recipe, list)
      end, b)
    end }
    showMenu(b, entries)
  end

  -- The game loads its profession windows as they are first opened.
  function Shop.ensureRecipeButtons()
    for _, w in ipairs(WINDOWS) do
      local parent, frame = w.on()
      if not w.button and type(parent) == "table" then
        local b = CreateFrame("Button", w.name, parent, "UIPanelButtonTemplate")
        w.button, b.read = b, w.read
        b:SetSize(130, 22)
        b:SetPoint("BOTTOMRIGHT", frame, "TOPRIGHT", w.x, w.y)
        b:SetText("Add to Tuppence")
        b:SetScript("OnClick", click)
        b:SetScript("OnEnter", function(self)
          GameTooltip:SetOwner(self, "ANCHOR_TOP")
          GameTooltip:AddLine("Tuppence")
          GameTooltip:AddLine("Puts this recipe on a recipe list. The Shopping tab at an auction house adds up what "
                              .. "the list takes, leaves out what you have, and finds the rest.", 1, 1, 1, true)
          GameTooltip:Show()
        end)
        b:SetScript("OnLeave", function() GameTooltip:Hide() end)
        dbg("recipes: %s is on its window.", w.name)
      end
    end
  end
end

---------------------------------------------------------------------------
-- Prices for other addons
--
-- TuppenceAPI is for any addon to use. What it has stays as it is: other
-- people's code rests on it.
--   TuppenceAPI.VERSION                  1
--   TuppenceAPI.GetPrice(item [, house])
--     item: an item's number (the cheapest of its random suffixes, if it
--           has any), or an item link (that very suffix).
--     house: "horde", "alliance" or "shared" (the goblin houses). Left out,
--           it is the house of the player's own side.
--     Gives the lowest buyout for one in copper, when that was read (as
--     time() gives it) and the house, or nil when there is no price.
--   TuppenceAPI.OnScan(fn)
--     fn(house, whole) is called after each scan, with the new prices in
--     place. whole is false when only some items were read.
--
-- The stand-in is a setting, off until the player ticks it: some addons know
-- no price source but Auctionator, so Tuppence answers the calls they make
-- to it. Only their names are Auctionator's; nothing else here is. It is the
-- one global that isn't named after Tuppence, and it is never made while
-- Auctionator itself is there.
---------------------------------------------------------------------------
do
  local WORD = { H = "horde", A = "alliance", S = "shared" }
  local INSTALLED = "Auctionator is installed, so addons ask it and not Tuppence."
  local listeners = {}      -- what OnScan was given
  local waiting = {}        -- and what the stand-in was
  local lows = {}           -- market -> { [item number] = its cheapest suffix's key }, made when asked for
  local askers = {}         -- who has asked the stand-in: debug names each once

  function Share.changed() lows = {} end

  local function ownHouse()
    local side = str(UnitFactionGroup("player"))
    return side == "Horde" and "H" or side == "Alliance" and "A" or nil
  end

  local function cheapestSuffix(m, id)
    if not lows[m] then
      local low, p = {}, here[m].p
      for key, price in pairs(p) do
        if type(key) == "string" then
          local of = splitKey(key)
          if not low[of] or price < p[low[of]] then low[of] = key end
        end
      end
      lows[m] = low
    end
    return lows[m][id]
  end

  local function getPrice(item, house)
    if not (db and here) or isSecret(item) or isSecret(house) then return end
    local m
    if house == nil then m = ownHouse() elseif type(house) == "string" then m = WORDS[house:lower()] end
    local s = m and here[m]
    if not s then return end
    local id, suffix = num(item), 0
    if not id then id, suffix = itemOf(item) end
    if not id then return end
    local key = keyOf(id, suffix)
    if suffix == 0 then
      local other = cheapestSuffix(m, id)
      if other and (not s.p[key] or s.p[other] < s.p[key]) then key = other end
    end
    local price = s.p[key]
    if not price then return end
    return price, (s.t and num(s.t[key])) or s.at, WORD[m]
  end

  -- Another addon's function: its error is reported as its own, and stops
  -- neither the scan nor the next one.
  local function call(fn, ...)
    local worked, err = pcall(fn, ...)
    if not worked and type(geterrorhandler) == "function" then pcall(geterrorhandler(), err) end
  end

  function Share.scanned(m, whole)
    for _, fn in ipairs(listeners) do call(fn, WORD[m], whole) end
    -- To these it means "the whole house was read just now".
    if db.standIn and whole and m == ownHouse() then
      for _, fn in ipairs(waiting) do call(fn) end
    end
  end

  TuppenceAPI = {
    VERSION = 1,
    GetPrice = getPrice,
    OnScan = function(fn)
      if type(fn) ~= "function" then error("TuppenceAPI.OnScan takes a function", 2) end
      listeners[#listeners + 1] = fn
    end,
  }

  local function priceFor(caller, item)
    if debugging then
      local who = str(caller) or "an addon with no name"
      if not askers[who] then
        askers[who] = true
        dbg("%s asked Auctionator for a price, and Tuppence answers.", who)
      end
    end
    return (getPrice(item))
  end

  local function daysOld(_, item)
    local price, at = getPrice(item)
    if price then return math.floor(math.max(0, time() - at) / 86400) end
  end

  -- One line of a shopping list, as the next function writes it or as a name
  -- alone, in quotes or not.
  local function wanted(line)
    line = str(line)
    if not line then return end
    local name, n = line:match('^"([^"]+)" x(%d+)$')
    if not name then name = strtrim((line:match("^[^;]*"):gsub('"', ""))) end
    if name ~= "" then return { name = name, n = math.max(1, tonumber(n) or 1) } end
  end

  local function searchString(_, term)
    return format('"%s" x%d', term.searchString, num(term.quantity) or 1)
  end

  -- An error here tells the addon that asked that there is no list.
  local function shoppingList(caller, name, lines)
    local wants = {}
    for _, line in ipairs(type(lines) == "table" and lines or {}) do wants[#wants + 1] = wanted(line) end
    local list, n, unknown = Shop.receive(name, wants)
    if not list then error("Tuppence made no list: " .. n, 0) end
    say("%s filled the recipe list %s with %s. It is on the Shopping tab at the auction house.",
        str(caller) or "another addon", list.name, plural(n, "material", "materials"))
    if #unknown > 0 then
      say("%d more %s a name Tuppence doesn't know yet: %s%s.", #unknown, #unknown == 1 and "has" or "have",
          table.concat(unknown, ", ", 1, math.min(3, #unknown)), #unknown > 3 and " and others" or "")
    end
  end

  local standIn = {
    isTuppence = true,      -- for whoever wants to know who answers
    API = { v1 = {
      GetAuctionPriceByItemID = priceFor,
      GetAuctionPriceByItemLink = priceFor,
      GetAuctionAgeByItemID = daysOld,
      GetAuctionAgeByItemLink = daysOld,
      RegisterForDBUpdate = function(_, fn)
        if type(fn) == "function" then waiting[#waiting + 1] = fn end
      end,
      ConvertToSearchString = searchString,
      CreateShoppingList = shoppingList,
    } },
  }

  -- Puts the stand-in up or takes it down, as the setting says. Other addons
  -- look for it at PLAYER_LOGIN, so this is done as our saved data loads.
  function Share.put()
    if db.standIn then
      if Auctionator == nil then Auctionator = standIn end
    elseif Auctionator == standIn then
      Auctionator = nil
    end
  end

  function Share.answerForAuctionator(on)
    db.standIn = on
    Share.put()
    if Auctionator == standIn then
      say("addons that ask Auctionator for prices now get Tuppence's. Type /reload so they all notice.")
    elseif on then
      say(INSTALLED)
    else
      say("no longer answering for Auctionator. Type /reload so other addons notice.")
    end
  end

  -- For /tuppence status: nothing while the setting is off.
  function Share.status()
    if not db.standIn then return end
    say(Auctionator == standIn and "answering for Auctionator: addons that ask it for prices get these." or INSTALLED)
  end
end

---------------------------------------------------------------------------
-- Settings page (Options > AddOns > Tuppence)
---------------------------------------------------------------------------
-- The website that keeps the prices of every scan sent to it. It takes the
-- game's own saved file. The game lets an addon neither send that nor open a
-- web page, so the page and /tuppence export say how, and Save now has the
-- game write the file.
local SITE = "https://tuppence.wispy-nook.casa"     -- asks for a sign-in; its docs pages don't
local ABOUT = SITE .. "/docs/"
local GUIDE = SITE .. "/docs/importing/"
local FILTER_GUIDE = SITE .. "/docs/filters/"
-- Asked for when it is shown: which game this is isn't known until login.
local function savedPath()
  return (game == "forever" and "_forever_" or "_classic_era_")
         .. "/WTF/Account/<your account>/SavedVariables/Tuppence.lua"
end

-- From a click only. The game writes the saved files as it reloads.
local function saveNow()
  if scanning() then
    say("a scan is running, and its prices are only kept once it ends. Press Save now after it, or stop it first.")
    return
  end
  local reload = (type(C_UI) == "table" and C_UI.Reload) or ReloadUI
  if type(reload) ~= "function" then
    say("type /reload to save: the button can't do it here.")
    return
  end
  reload()
end

local function buildPanel()
  local page = CreateFrame("Frame", "TuppencePanel")

  local title = page:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
  title:SetPoint("TOPLEFT", 16, -16)
  title:SetText("Tuppence")
  local intro = page:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  intro:SetPoint("TOPLEFT", title, "BOTTOMLEFT", 0, -8)
  intro:SetText("Press Scan on the auction window to read its prices. /tuppence opens the price window, and "
                .. "/tuppence help lists the commands.")

  local function box(y, label, note, onClick)
    local b = CreateFrame("CheckButton", nil, page, "UICheckButtonTemplate")
    b:SetPoint("TOPLEFT", 16, y)
    b:SetScript("OnClick", function(self) onClick(self:GetChecked() and true or false) end)
    local text = page:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    text:SetPoint("TOPLEFT", 48, y - 4)
    text:SetText(label)
    local small = page:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    small:SetPoint("TOPLEFT", 48, y - 22)
    small:SetText(note)
    return b
  end

  page.tip = box(-64, "Prices on item tooltips",
                 "A line for each auction house that has a price for the item, with how long ago it was scanned.",
                 function(on) db.tip = on end)

  page.days = CreateFrame("EditBox", nil, page, "InputBoxTemplate")
  page.days:SetSize(34, 20)
  page.days:SetPoint("TOPLEFT", 24, -110)
  page.days:SetAutoFocus(false)
  page.days:SetMaxLetters(2)
  local function takeDays(self)
    if not setOldDays(self:GetText(), true) then self:SetText(tostring(db.oldDays)) end
    self:ClearFocus()
  end
  page.days:SetScript("OnEnterPressed", takeDays)
  page.days:SetScript("OnEditFocusLost", takeDays)
  page.days:SetScript("OnEscapePressed", function(self)
    self:SetText(tostring(db.oldDays))
    self:ClearFocus()
  end)
  local daysLabel = page:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  daysLabel:SetPoint("LEFT", page.days, "RIGHT", 8, 0)
  daysLabel:SetText("days before a price turns grey (1 to 60)")

  page.minimap = box(-140, "Show the minimap button",
                     "Left-click it for the price window, right-click it for this page, drag it round the minimap. "
                     .. "Same as /tuppence minimap.",
                     function(on) showMinimap(on) end)

  page.standIn = box(-186, "Answer for Auctionator",
                     "Addons that only know Auctionator's prices, such as Mastercraft, get Tuppence's. They will still "
                     .. "say Auctionator. Needs a /reload.",
                     function(on) Share.answerForAuctionator(on) end)

  page.debug = box(-232, "Debug messages",
                   "Print what Tuppence sees at an auction house, in grey, in your chat window. Same as "
                   .. "/tuppence debug. Stays on until you switch it off.",
                   function(on) switchDebug(on) end)

  -- Sending the prices to the website.
  local heading = page:CreateFontString(nil, "ARTWORK", "GameFontNormal")
  heading:SetPoint("TOPLEFT", 16, -284)
  heading:SetText("Send your prices to the website")

  -- An address to copy: a click picks all of it, and typing puts it back.
  local function address(y, text, about)
    local b = CreateFrame("EditBox", nil, page, "InputBoxTemplate")
    b:SetSize(340, 20)
    b:SetPoint("TOPLEFT", 24, y)
    b:SetAutoFocus(false)
    b:SetText(text)
    b:SetScript("OnEditFocusGained", function(self) self:HighlightText() end)
    b:SetScript("OnEditFocusLost", function(self) self:HighlightText(0, 0) end)
    b:SetScript("OnTextChanged", function(self, typed)
      if not typed then return end
      self:SetText(text)
      self:HighlightText()
    end)
    b:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    b:SetScript("OnEnterPressed", function(self) self:ClearFocus() end)
    local note = page:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    note:SetPoint("LEFT", b, "RIGHT", 8, 0)
    note:SetText(about)
    return b
  end

  page.steps = page:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  page.steps:SetPoint("TOPLEFT", 20, -306)
  page.steps:SetJustifyH("LEFT")
  page.steps:SetSpacing(3)
  page.steps:SetText("1. Scan an auction house.\n"
                     .. "2. Press Save now (or type /reload, or log out): the game then writes Tuppence's file.\n"
                     .. "3. Sign in to the website and upload Tuppence.lua on the Imports page. In the game's folder it is\n"
                     .. "    " .. savedPath() .. "\n"
                     .. "    (A character's own folder has a small Tuppence.lua too. That one has no prices.)")
  page.save = CreateFrame("Button", nil, page, "UIPanelButtonTemplate")
  page.save:SetSize(100, 22)
  page.save:SetPoint("TOPLEFT", 18, -390)
  page.save:SetText("Save now")
  page.save:SetScript("OnClick", saveNow)
  local saves = page:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  saves:SetPoint("LEFT", page.save, "RIGHT", 8, 0)
  saves:SetText("Reloads the game's windows, as /reload does.")
  local guide = page:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  guide:SetPoint("TOPLEFT", 20, -424)
  guide:SetText("To copy an address, click it and press Ctrl+C:")
  page.about = address(-440, ABOUT, "What the website is")
  page.guide = address(-462, GUIDE, "The steps in full")
  page.filters = address(-484, FILTER_GUIDE, "The words for filters, with examples")
  page.site = address(-506, SITE, "Where to upload (asks you to sign in)")

  page:SetScript("OnShow", function()
    page.tip:SetChecked(db.tip)
    page.days:SetText(tostring(db.oldDays))
    page.minimap:SetChecked(not db.minimap.hide)
    page.standIn:SetChecked(db.standIn)
    page.debug:SetChecked(debugging)
  end)

  local category = Settings.RegisterCanvasLayoutCategory(page, "Tuppence")
  Settings.RegisterAddOnCategory(category)
  panel, panelCategory = page, category
end

local function openSettings()
  if not panelCategory then
    say("there is no settings page here. /tuppence help lists what the commands can set.")
  elseif InCombatLockdown and InCombatLockdown() then
    -- Opening the settings is protected: in a fight the game blocks it and blames the addon.
    say("the settings can't be opened in a fight. Try again after it.")
  else
    pcall(Settings.OpenToCategory, panelCategory:GetID())
  end
end

---------------------------------------------------------------------------
-- The minimap button
---------------------------------------------------------------------------
-- Left-click opens the price window, or closes it. Right-click opens the
-- settings. The button sits on the minimap's edge at TuppenceDB.minimap.angle
-- (degrees, 0 = right, 90 = top) and can be dragged around it, as Pantry's
-- and Shipshape's can.
do
  local ICON = "Interface\\Icons\\INV_Misc_Coin_06"   -- copper coins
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
    GameTooltip:AddLine("Tuppence")
    local now = time()
    for _, m in ipairs(MARKETS) do
      local s = here and here[m]
      if s then
        GameTooltip:AddLine(COLOR[m] .. LABEL[m] .. "|r: " .. whenScanned(s, now), 1, 1, 1)
      else
        GameTooltip:AddLine(LABEL[m] .. ": not scanned yet", 0.6, 0.6, 0.6)
      end
    end
    GameTooltip:AddLine("Left-click: the price window", 0.5, 0.8, 1)
    GameTooltip:AddLine("Right-click: settings", 0.5, 0.8, 1)
    GameTooltip:AddLine("Drag: move around the minimap", 0.5, 0.8, 1)
    GameTooltip:Show()
  end

  function buildMinimap()
    if type(Minimap) ~= "table" then return end
    local b = CreateFrame("Button", "TuppenceMinimapButton", Minimap)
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
      if which == "RightButton" then openSettings() else toggleWindow() end
    end)
    b:SetScript("OnDragStart", function(self) self:SetScript("OnUpdate", followCursor) end)
    b:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
    b:SetScript("OnEnter", showTip)
    b:SetScript("OnLeave", function() GameTooltip:Hide() end)

    button = b
    put()
    showMinimap()
  end

  -- Show or hide the button: on, off, or as saved when nothing is said.
  -- Returns whether there is a button at all.
  function showMinimap(show)
    if show ~= nil then db.minimap.hide = not show end
    if button then button:SetShown(not db.minimap.hide) end
    if panel then panel.minimap:SetChecked(not db.minimap.hide) end
    return button ~= nil
  end
end

---------------------------------------------------------------------------
-- Commands
---------------------------------------------------------------------------
local HELP = {
  "/tuppence  -  open or close the price window",
  "/tuppence filter qty<500 -herb  -  add filters to the price window; /tuppence filter clear takes them all off",
  "/tuppence help filters  -  the words a filter can be typed with",
  "/tuppence fav [item]  -  put a shift-clicked item among your favourites, or take it off",
  "/tuppence watch [item]  -  the same for the watch list: after a scan, chat says which watched prices changed",
  "/tuppence group Name [item]  -  make a group, or put an item in it or take it out",
  "/tuppence ungroup Name  -  delete a group",
  "/tuppence groups  -  list your groups",
  "/tuppence scan  -  read the prices of the auction house you have open (the Scan button does the same)",
  "/tuppence scan watch, fav, a group's name or a category  -  a quick scan: only those prices are read, and the "
    .. "rest keep what they had (the Quick scan button has them in a menu)",
  "/tuppence stop  -  stop a scan; nothing is saved",
  "/tuppence shop  -  open or close the shopping page on the auction window (its Shopping tab does the same)",
  "/tuppence shop Name [item]  -  make a shopping list, or put a shift-clicked item on it or take it off",
  "Recipe lists: press Add to Tuppence on your profession window, then search the list on the shopping page",
  "/tuppence market horde, alliance, shared or auto  -  say which auction house this place is, if Tuppence has it wrong",
  "/tuppence status  -  what has been scanned on this realm, and when",
  "/tuppence old 3  -  how many days before a price turns grey",
  "/tuppence forget horde, alliance, shared or all  -  drop this realm's prices",
  "/tuppence minimap  -  hide the minimap button, or show it again",
  "/tuppence export  -  how to send your prices to the website, where every scan is kept",
  "/tuppence settings  -  open the settings page",
  "/tuppence debug  -  print what Tuppence sees at an auction house",
  "Options > AddOns > Tuppence has the tooltip switch, the days, the minimap button, the debug switch, and a box that "
    .. "lets addons that only know Auctionator, such as Mastercraft, use these prices",
}

local HELP_FILTERS = {
  "In the price window, type filters in the search box and press Enter. /tuppence filter takes the same words.",
  "qty<500  price<2g50s  spread>5s  spread>25%  -  numbers: <, <=, >, >= and = all work, and spread>.25 is 25% too",
  "qty@horde<500  price@shared<1g  qty@all>1000  -  at one house, or all houses added up; without @ it is any house",
  "price:1g-50g  spread:5s-1g  -  a range",
  "rare  quality>=rare  horde  houses>=2  fav  watch  -  a quality, where it has a price, your lists",
  "herb  recipe  tradegoods  armor/cloth  cat:herb  -  a category of what was scanned; a group goes by its name, or group:name",
  "-herb or not herb  -  everything but; it works on any filter",
  "Other words search item names. A word in quotes is always part of a name, and name:word is a filter on it.",
  "All of them with examples: " .. FILTER_GUIDE .. "  (net, age and fresh work on the website only.) /tuppence settings "
    .. "has the address to copy.",
}

-- The item a command was given: a shift-clicked link, or its number.
local function itemGiven(text)
  local id, suffix = itemOf(text)
  if not id then id = tonumber(text) end
  if id and id > 0 then return keyOf(id, suffix or 0) end
end

local function listCommand(list, text)
  local key = itemGiven(text)
  if not key then
    say("say which item: /tuppence %s and a shift-clicked item.", list)
    return
  end
  local on = Lists.toggle(list, key)
  local name = Lists.nameOf(key)
  if list == "fav" then
    say(on and "%s is a favourite now." or "%s is no longer a favourite.", name)
  else
    say(on and "%s is on the watch list now." or "%s is no longer on the watch list.", name)
  end
  refreshWindow()
end

local function groupCommand(text)
  local name, item = text, nil
  local at = text:find("|c", 1, true) or text:find("|H", 1, true) or text:find("item:", 1, true)
  if at then name, item = text:sub(1, at - 1), text:sub(at) end
  name = strtrim(name)
  if name == "" then
    say("give the group a name: /tuppence group Alchemy mats, and a shift-clicked item to put in it.")
    return
  end
  local g = Lists.group(name)
  if not g then
    local why
    g, why = Lists.newGroup(name)
    if not g then say("%s", why) return end
    if not item then say("made the group %s.", g.name) end
  elseif not item then
    local n = 0
    for _ in pairs(g.items) do n = n + 1 end
    say("%s has %s.", g.name, n == 0 and "no items" or plural(n, "item", "items"))
  end
  if item then
    local key = itemGiven(item)
    if not key then say("that isn't an item: shift-click one after the group's name.") return end
    local on = Lists.toggle("g:" .. g.name, key)
    say(on and "%s is in %s now." or "%s is no longer in %s.", Lists.nameOf(key), g.name)
  end
  refreshWindow()
end

-- /tuppence shop Name [item]: a shopping list is made, told about, or given
-- an item (or has it taken off).
local function shopCommand(text)
  local name, item = text, nil
  local at = text:find("|c", 1, true) or text:find("|H", 1, true) or text:find("item:", 1, true)
  if at then name, item = text:sub(1, at - 1), text:sub(at) end
  name = strtrim(name)
  if name == "" then
    say("give the shopping list a name: /tuppence shop Tailoring, and a shift-clicked item to put on it.")
    return
  end
  local list = Shop.list(name)
  if not list then
    local why
    list, why = Shop.newList(name)
    if not list then say("%s", why) return end
    if not item then say("made the shopping list %s.", list.name) end
  elseif list.recipes then
    if item then
      say("%s", Shop.recipesOnly(list))
    else
      say("%s has %s.", list.name, #list.recipes == 0 and "no recipes" or plural(#list.recipes, "recipe", "recipes"))
    end
    return
  elseif not item then
    say("%s has %s.", list.name, #list.lines == 0 and "no lines" or plural(#list.lines, "line", "lines"))
  end
  if item then
    local key = itemGiven(item)
    if not key then say("that isn't an item: shift-click one after the list's name.") return end
    local on = Shop.has(list, { i = key })
    if on then
      tremove(list.lines, on)
      say("%s is no longer on %s.", Lists.nameOf(key), list.name)
    else
      local added, why = Shop.add(list, { i = key })
      if added then say("%s is on %s now.", Lists.nameOf(key), list.name) else say("%s", why) end
    end
  end
  Shop.refresh()
end

local function filterCommand(text)
  if text:lower() == "clear" then
    db.window.filters = {}
  elseif text ~= "" then
    local left, errors = Filters.apply(text)
    for _, line in ipairs(errors) do say("%s", line) end
    if left ~= "" and #errors == 0 then
      say("%s isn't a filter. Words that aren't filters search names in the window's search box.", left)
    end
  end
  local line = Filters.describe()
  if line then say("filters: %s.", line) else say("no filters.") end
  if text == "" then say("the words to use: /tuppence help filters, or with examples at %s", FILTER_GUIDE) end
  refreshWindow()
end

---------------------------------------------------------------------------
-- The ledger: the player's own sales and purchases
--
-- Neither game tells an addon that an auction sold. The auction house's
-- letters do: both games read them with the same calls (GetInboxHeaderInfo,
-- GetInboxInvoiceInfo), and Blizzard's mail window shows a sale or a
-- purchase from the invoice. So the ledger is read from the inbox while the
-- mailbox is open, and a row is dated by when it was read, with the days
-- the letter had left, from which its sending can be worked out.
--
-- here.ledger is a list of rows, oldest first:
--   n     the row's number on this realm; here.seq is the last one given
--   at    when the letter was read; left = the days it had left then
--   k     "sold", "bought", "expired" or "cancelled"
--   m     the house, "H" or "A", when the sender names a faction; who = the sender
--   i     the item, as prices are keyed, when it is known; name = its name
--   c     how many; p = what the lot went for; b = its buyout
--   d, f  for a sale: the deposit that came back, and the house's cut
-- No player's name is kept. A letter is known again by what it says and
-- not by its money or its item, which the player takes out of it.
-- TuppenceCharDB.mail has, for each thing a letter can say, when each such
-- letter in this character's inbox at the last look runs out. More letters
-- saying it than last time are new. An empty inbox may be one the game
-- hasn't filled yet, so it changes nothing but TuppenceCharDB.emptied, and
-- at the next look a letter is one of the old ones only if it runs out
-- when one of them did.
---------------------------------------------------------------------------
do
  local KEEP = 5000                 -- rows kept for a realm; the oldest go first
  local SAME = 3600                 -- one letter's end, worked out twice, differs by less than this

  -- Is the mailbox open? The game is asked, and its mail window: an inbox
  -- seen at any other time may simply not be loaded.
  local function mailboxOpen()
    local ask = C_PlayerInteractionManager and C_PlayerInteractionManager.IsInteractingWithNpcOfType
    local kind = Enum and Enum.PlayerInteractionType and Enum.PlayerInteractionType.MailInfo
    local answered = false
    if type(ask) == "function" and kind ~= nil then
      local worked, yes = pcall(ask, kind)
      if worked and not isSecret(yes) then
        if yes == true then return true end
        answered = true
      end
    end
    local frame = MailFrame
    if type(frame) == "table" and type(frame.IsShown) == "function" then return frame:IsShown() == true end
    return not answered             -- nothing to ask: the event is believed
  end

  -- "Auction expired: %s" as a pattern that gives the item's name.
  local function words(text)
    text = str(text)
    if not text then return end
    text = text:gsub("%%%d?%$?s", "\1"):gsub("[%^%$%(%)%%%.%[%]%*%+%-%?]", "%%%0"):gsub("\1", "(.+)")
    return "^" .. text .. "$"
  end

  local function house(sender)
    local horde, alliance = str(FACTION_HORDE), str(FACTION_ALLIANCE)
    if not sender then return end
    if horde and sender:find(horde, 1, true) then return "H" end
    if alliance and sender:find(alliance, 1, true) then return "A" end
  end

  -- The one scanned item of that name, or nil when there is none or more.
  local function named(name, index)
    if not index.made then
      index.made = true
      for key, saved in pairs(here.names) do
        local text = type(saved) == "string" and saved:sub(2)
        if text then index[text] = index[text] == nil and key or false end
      end
    end
    return index[name] or nil
  end

  -- One letter as a ledger row and what it is known by, or nothing for a
  -- letter that is no sale, purchase or auction come back.
  local function letter(i, index, expired, removed)
    local _, _, sender, subject, _, _, daysLeft, _, _, _, _, canReply = GetInboxHeaderInfo(i)
    local invoice, itemName, _, bid, buyout, deposit, cut, _, _, _, count = GetInboxInvoiceInfo(i)
    invoice, subject = str(invoice), str(subject)
    local row = { at = time(), left = num(daysLeft), who = str(sender) }
    local sig
    if invoice == "seller" or invoice == "buyer" then
      row.k = invoice == "seller" and "sold" or "bought"
      row.name, row.c, row.p, row.b = str(itemName), num(count), num(bid), num(buyout)
      if row.k == "sold" then row.d, row.f = num(deposit), num(cut) end
      sig = table.concat({ row.k, row.name or "", row.c or "", row.p or "", row.b or "", row.d or "", row.f or "" }, "|")
    elseif subject and not isSecret(canReply) and canReply ~= true then
      local name = expired and subject:match(expired)
      if name then
        row.k = "expired"
      else
        name = removed and subject:match(removed)
        if name then row.k = "cancelled" end
      end
      if not row.k then return end
      row.name = name
      sig = row.k .. "|" .. subject
    else
      return
    end
    row.m = house(row.who)
    -- The item itself, while it is still in the letter.
    local id, suffix = itemOf(GetInboxItemLink and GetInboxItemLink(i, 1))
    if id then
      row.i = keyOf(id, suffix)
      local _, _, _, held = GetInboxItem(i, 1)
      row.c = row.c or num(held)
    elseif row.name then
      row.i = named(row.name, index)
    end
    return row, sig
  end

  -- Reads the inbox and notes each auction letter that wasn't there at the
  -- last look.
  function Ledger.read()
    if not mailboxOpen() then return end
    Shop.collected()
    local saved = TuppenceCharDB
    local total = num((GetInboxNumItems())) or 0
    if total == 0 then
      if next(saved.mail) then saved.emptied = true end
      dbg("mail: the inbox is empty.")
      return
    end
    local known, emptied = saved.mail, saved.emptied == true
    local seen, fresh, index, letters = {}, {}, {}, 0
    local expired, removed = words(AUCTION_EXPIRED_MAIL_SUBJECT), words(AUCTION_REMOVED_MAIL_SUBJECT)
    for i = 1, total do
      local row, sig = letter(i, index, expired, removed)
      if row then
        letters = letters + 1
        local ends = row.left and (row.at + row.left * 86400) or 0
        local list, old = seen[sig] or {}, known[sig] or {}
        seen[sig] = list
        list[#list + 1] = ends
        local new = #list > #old
        if emptied then
          new = true
          for j, was in ipairs(old) do
            if was and (ends == 0 or was == 0 or math.abs(was - ends) < SAME) then
              old[j], new = false, false
              break
            end
          end
        end
        if new then fresh[#fresh + 1] = row end
      end
    end
    saved.mail, saved.emptied = seen, nil
    dbg("mail: %s, %d new%s.", plural(letters, "auction letter", "auction letters"), #fresh,
        emptied and ", after an empty inbox" or "")
    if #fresh == 0 then return end
    local rows = here.ledger or {}
    here.ledger = rows
    for _, row in ipairs(fresh) do
      here.seq = (here.seq or 0) + 1
      row.n = here.seq
      rows[#rows + 1] = row
      dbg("%s %s x%s%s, from %s, %.1f days left.", row.k, tostring(row.name), tostring(row.c or "?"),
          row.p and (" for " .. coins(row.p)) or "", tostring(row.who), row.left or -1)
    end
    local over = #rows - KEEP
    if over > 0 then
      for i = 1, #rows do rows[i] = rows[i + over] end
    end
  end

  function Ledger.count() return here.ledger and #here.ledger or 0 end
end

local function status()
  local now = time()
  for _, m in ipairs(MARKETS) do
    local s = here[m]
    if s then
      local n = 0
      for _ in pairs(s.p) do n = n + 1 end
      say("%s: %s, %s", LABEL[m], plural(n, "item", "items"), whenScanned(s, now))
    else
      say("%s: not scanned yet", LABEL[m])
    end
  end
  if Ledger.count() > 0 then
    say("%s of your own sales and purchases noted from the mail.", commas(Ledger.count()))
  end
  Share.status()
end

local function setMarket(word)
  if not atAuctionHouse() then
    say("open an auction house first, then say which one it is.")
    return
  end
  local market = WORDS[word]
  if market then
    db.places[placeKey()] = market
    say("this place is filed as %s from now on.", LABEL[market])
  elseif word == "auto" then
    db.places[placeKey()] = nil
    say("this place is back to automatic.")
  else
    say("say which: /tuppence market horde, alliance, shared or auto.")
    return
  end
  if debugging then tellWhere() end
  updateButton()
end

local function forget(word)
  local market = WORDS[word]
  if market then
    here[market] = nil
    say("%s prices forgotten.", LABEL[market])
  elseif word == "all" then
    for _, m in ipairs(MARKETS) do here[m] = nil end
    say("all of this realm's prices forgotten.")
  else
    say("say which: /tuppence forget horde, alliance, shared or all.")
    return
  end
  Data.changed()
  if refreshWindow then refreshWindow() end
end

SLASH_TUPPENCE1 = "/tuppence"
SLASH_TUPPENCE2 = "/tup"
SlashCmdList.TUPPENCE = function(msg)
  if not (db and here) then
    say("didn't finish loading. Try /reload, and check for errors.")
    return
  end
  local word, raw = strtrim(msg or ""):match("^(%S*)%s*(.-)$")
  local rest = raw:lower()
  word = word:lower()
  if word == "" then
    toggleWindow()
  elseif word == "scan" then
    if raw == "" then
      startScan()
    else
      local picks = Filters.picks(raw)
      if picks then
        startScan(picks)
      else
        say("there is no list, group or category called %s. A quick scan takes watch, fav, a group's name or a "
            .. "category of what was scanned, such as recipe.", raw)
      end
    end
  elseif word == "stop" then
    if not stopScan() then say("no scan is running.") end
  elseif word == "shop" then
    if raw == "" then Shop.toggle() else shopCommand(raw) end
  elseif word == "market" then
    setMarket(rest)
  elseif word == "status" then
    status()
  elseif word == "old" then
    setOldDays(rest)
  elseif word == "forget" then
    forget(rest)
  elseif word == "export" then
    say("the website keeps the prices of every scan you send it: %s", ABOUT)
    say("scan, then /reload so the game writes Tuppence's file, then sign in at %s and upload Tuppence.lua on the "
        .. "Imports page.", SITE)
    say("the file is %s in the game's folder. The small one in a character's own folder has no prices.", savedPath())
    say("the steps in full: %s  /tuppence settings has the addresses to copy.", GUIDE)
  elseif word == "settings" or word == "options" then
    openSettings()
  elseif word == "debug" then
    switchDebug(not debugging)
  elseif word == "filter" or word == "filters" then
    filterCommand(raw)
  elseif word == "fav" or word == "watch" then
    listCommand(word, raw)
  elseif word == "group" then
    groupCommand(raw)
  elseif word == "ungroup" then
    local g = Lists.dropGroup(raw)
    if g then say("the group %s is deleted.", g.name) else say("there is no group called %s.", raw) end
    refreshWindow()
  elseif word == "groups" then
    if #db.groups == 0 then say("no groups yet. /tuppence group Name makes one.") end
    for _, g in ipairs(db.groups) do
      local n = 0
      for _ in pairs(g.items) do n = n + 1 end
      say("%s: %s", g.name, n == 0 and "no items" or plural(n, "item", "items"))
    end
  elseif word == "minimap" then
    local show = db.minimap.hide
    if not showMinimap(show) then
      say("there is no minimap here to put a button on.")
    elseif show then
      say("the minimap button is showing.")
    else
      say("the minimap button is hidden. /tuppence minimap brings it back.")
    end
  elseif word == "help" then
    for _, line in ipairs(rest == "filters" and HELP_FILTERS or HELP) do say("%s", line) end
  else
    say("no command called %s. Type /tuppence help for commands.", word)
  end
end

---------------------------------------------------------------------------
-- Startup
---------------------------------------------------------------------------
local events = CreateFrame("Frame")
for _, e in ipairs({ "ADDON_LOADED", "PLAYER_LOGIN", "AUCTION_HOUSE_SHOW", "AUCTION_HOUSE_CLOSED",
                     "AUCTION_ITEM_LIST_UPDATE", "AUCTION_HOUSE_BROWSE_RESULTS_UPDATED",
                     "AUCTION_HOUSE_BROWSE_RESULTS_ADDED", "AUCTION_HOUSE_BROWSE_FAILURE",
                     "GET_ITEM_INFO_RECEIVED", "MAIL_INBOX_UPDATE", "TRADE_SKILL_SHOW", "CRAFT_SHOW" }) do
  pcall(events.RegisterEvent, events, e)   -- each game knows only some of these
end
for _, e in ipairs(Shop.EVENTS) do pcall(events.RegisterEvent, events, e) end   -- Forever's, for the shopping page
events:SetScript("OnEvent", function(self, event, arg1, arg2)
  if event == "ADDON_LOADED" then
    if arg1 ~= ADDON then return end
    TuppenceDB = type(TuppenceDB) == "table" and TuppenceDB or {}
    db = TuppenceDB
    -- Per character: the auction letters its inbox held at the last look.
    TuppenceCharDB = type(TuppenceCharDB) == "table" and TuppenceCharDB or {}
    if type(TuppenceCharDB.mail) ~= "table" then TuppenceCharDB.mail = {} end
    for sig, ends in pairs(TuppenceCharDB.mail) do
      local kept = {}
      for _, at in ipairs(type(ends) == "table" and ends or {}) do
        if type(at) == "number" then kept[#kept + 1] = at end
      end
      TuppenceCharDB.mail[sig] = type(sig) == "string" and #kept > 0 and kept or nil
    end
    tidy()
    debugging = db.debug
    Share.put()
  elseif not db then
    return
  elseif event == "PLAYER_LOGIN" then
    -- The old auction calls mean Classic Era; without them it is the new house.
    if type(QueryAuctionItems) ~= "function" and type(C_AuctionHouse) == "table" and C_AuctionHouse.SendBrowseQuery then
      game = "forever"
    end
    local key = game .. "|" .. (str(GetRealmName and GetRealmName()) or "")
    if type(db.realms[key]) ~= "table" then db.realms[key] = { names = {} } end
    here = db.realms[key]
    hookTooltips()
    -- The page is an extra: a game that won't take it still gets the rest.
    local built, err = pcall(buildPanel)
    if not built then panelError = err end
    built, err = pcall(buildMinimap)        -- another extra
    if not built then dbg("no minimap button: %s", tostring(err)) end
    if debugging then say("debug is on. /tuppence debug or the settings page switches it off.") end
  elseif not here then
    return
  elseif event == "AUCTION_HOUSE_SHOW" then
    shownByEvent = true
    ensureButton()
    updateButton()
    local made, err = pcall(Shop.ensureTab)     -- an extra: /tuppence shop works without it
    if not made then dbg("no Shopping tab: %s", tostring(err)) end
    if debugging then tellWhere() end
  elseif event == "TRADE_SKILL_SHOW" or event == "CRAFT_SHOW" then
    -- An extra, like the tab. Once more a moment later, in case the game
    -- hears the event after us and its window isn't loaded yet.
    local function buttons()
      local made, err = pcall(Shop.ensureRecipeButtons)
      if not made then dbg("no button on the profession window: %s", tostring(err)) end
    end
    buttons()
    C_Timer.After(0, buttons)
  elseif event == "AUCTION_HOUSE_CLOSED" then
    shownByEvent = false
    stopScan("the auction window closed")
    Shop.closed()
  elseif Shop.EVENTS[event] then
    Shop.event(event, arg1, arg2)
  elseif event == "AUCTION_ITEM_LIST_UPDATE" then
    onListUpdate()
  elseif event == "AUCTION_HOUSE_BROWSE_RESULTS_UPDATED" then
    onBrowseUpdated()
  elseif event == "AUCTION_HOUSE_BROWSE_RESULTS_ADDED" then
    onBrowseAdded(arg1)
  elseif event == "AUCTION_HOUSE_BROWSE_FAILURE" then
    stopScan("the auction house refused the search")
  elseif event == "MAIL_INBOX_UPDATE" then
    local worked, err = pcall(Ledger.read)
    if not worked then dbg("the mail couldn't be read: %s", tostring(err)) end
  elseif event == "GET_ITEM_INFO_RECEIVED" then
    onItemInfo(arg1)
  end
end)

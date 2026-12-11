-- Tuppence: scans the auction house and keeps three markets apart: the Horde
-- house, the Alliance house and the goblin (shared) one. Item tooltips show
-- each market's price, and a searchable window lists every item scanned.
local ADDON = ...

local db, here            -- TuppenceDB, and this game and realm's prices in it
local game = "era"        -- "era" (Classic Era) or "forever"
local debugging = false
local panel, panelCategory, panelError  -- our page in the game's settings window, or why there isn't one
local window              -- the price window, made the first time it is opened
local scanButton          -- our button on the game's auction window
-- Set further down, called from above.
local refreshWindow, updateButton, onItemInfo

local MARKETS = { "H", "A", "S" }
local LABEL = { H = "Horde", A = "Alliance", S = "Shared" }
local COLOR = { H = "|cffff5040", A = "|cff4a9eff", S = "|cffffd100" }
local WORDS = { horde = "H", alliance = "A", shared = "S", neutral = "S", goblin = "S" }
local GREY = "|cff808080"

local function say(fmt, ...) print("|cffe6b422Tuppence|r: " .. format(fmt, ...)) end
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

-- A price in copper as "12g 34s 56c". Coloured coin letters unless bare.
local function coins(copper, bare)
  copper = math.floor(copper + 0.5)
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
--   H = { at = <when scanned>, n = <lots seen>, p = { [item] = <copper for one> } },
--   A = ..., S = ...,
-- }
-- A market that was never scanned has no entry. One scan replaces a
-- market's whole entry.
---------------------------------------------------------------------------
local function tidy()
  db.v = 1
  db.debug = db.debug == true
  if db.tip ~= false then db.tip = true end
  if type(db.oldDays) ~= "number" or db.oldDays < 1 or db.oldDays > 60 then db.oldDays = 3 end
  db.oldDays = math.floor(db.oldDays)
  if type(db.window) ~= "table" then db.window = {} end
  if type(db.window.sort) ~= "table" then db.window.sort = {} end
  if db.window.both ~= false then db.window.both = true end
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
      for _, m in ipairs(MARKETS) do
        local s = r[m]
        if type(s) ~= "table" or type(s.p) ~= "table" or type(s.at) ~= "number" then
          r[m] = nil
        elseif type(s.n) ~= "number" then
          s.n = 0
        end
      end
    end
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
-- A scan collects into its own table and replaces the market's saved entry
-- only when it finishes, so a scan that is stopped saves nothing.
---------------------------------------------------------------------------
local startScan, stopScan, scanning
local onListUpdate, onBrowseUpdated, onBrowseAdded

do
  local TICK = 0.1          -- seconds between looks at how the scan is doing
  local CHUNK = 2500        -- lots read per tick from a whole-house answer
  local PAGE = 50           -- lots on a page
  local QUIET = 30          -- seconds without an answer before giving up
  local QUIET_ALL = 90      -- the same for a whole-house search, which is slow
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
    if scan.mode == "pages" and scan.pages and scan.pages > 0 then
      return format("%d%%", math.floor(scan.page / scan.pages * 100))
    elseif scan.mode == "all" and scan.state == "read" and scan.total > 0 then
      return format("%d%%", math.floor((scan.index - 1) / scan.total * 100))
    elseif scan.mode == "browse" and scan.count > 0 then
      return commas(scan.count)
    end
    return "..."
  end

  function updateButton()
    if not scanButton then return end
    if scan then
      scanButton:SetText("Stop (" .. progress() .. ")")
    else
      local market = marketHere()
      scanButton:SetText("Scan (" .. (market and LABEL[market] or "?") .. ")")
    end
  end

  function stopScan(why)
    if not scan then return false end
    scan = nil
    if why then
      say("scan stopped: %s. Nothing was saved.", why)
    else
      say("scan stopped. Nothing was saved.")
    end
    updateButton()
    return true
  end

  local function finishScan()
    local s = scan
    scan = nil
    here[s.market] = { at = time(), n = s.lots, p = s.prices }
    local items = 0
    for key in pairs(s.prices) do
      items = items + 1
      if s.names[key] then here.names[key] = s.names[key] end
    end
    say("%s scan done: %s priced, from %s on sale.", LABEL[s.market], plural(items, "item", "items"),
        plural(s.lots, "lot", "lots"))
    dbg("that took %d seconds (%s).", GetTime() - s.started, s.mode or "?")
    updateButton()
    if refreshWindow then refreshWindow() end
  end

  local function add(s, id, suffix, unit, name, quality)
    local key = keyOf(id, suffix)
    if unit < 1 then unit = 1 end
    local old = s.prices[key]
    if not old or unit < old then s.prices[key] = unit end
    if name and not s.names[key] then s.names[key] = named(name, quality) end
  end

  -- Classic Era ----------------------------------------------------------
  local function readLots(s, first, last)
    for i = first, last do
      local name, _, count, quality, _, _, _, _, _, buyout, _, _, _, _, _, _, id = GetAuctionItemInfo("list", i)
      if type(id) == "number" and type(buyout) == "number" and buyout > 0 then
        if type(count) ~= "number" or count < 1 then count = 1 end
        local _, suffix = itemOf(GetAuctionItemLink("list", i))
        add(s, id, suffix or 0, math.floor(buyout / count), str(name), quality)
      end
    end
  end

  local function stepLegacy(s, now)
    if s.state == "send" then
      local can, canAll = CanSendAuctionQuery()
      if can then
        if not s.mode then
          s.mode, s.page = canAll and "all" or "pages", 0
          dbg(canAll and "reading the whole house in one go." or "the whole house isn't allowed yet: going page by page.")
        end
        QueryAuctionItems("", nil, nil, s.page, false, -1, s.mode == "all", false, nil)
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
          s.state, s.index, s.total, s.lots = "read", 1, batch, batch
          dbg("the house answered with %d lots (it says %d in all).", batch, total)
        else
          readLots(s, 1, batch)
          s.lots, s.pages, s.page = total, math.ceil(total / PAGE), s.page + 1
          if s.page == 1 then dbg("first page in: %d lots on it, %d in all, %d pages.", batch, total, s.pages) end
          if s.page >= s.pages then return finishScan() end
          s.state, s.sentAt = "send", now
        end
      elseif now - s.sentAt > (s.mode == "all" and QUIET_ALL or QUIET) then
        stopScan("the auction house stopped answering")
      end
    elseif s.state == "read" then
      local last = math.min(s.total, s.index + CHUNK - 1)
      readLots(s, s.index, last)
      s.index = last + 1
      if s.index > s.total then return finishScan() end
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

  local function browseQuery()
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
    return { searchString = "", sorts = sorts, filters = filters }
  end

  local function addResults(s, list)
    if type(list) ~= "table" then return end
    for _, r in ipairs(list) do
      local key, unit = r.itemKey, num(r.minPrice)
      local id = type(key) == "table" and num(key.itemID)
      if id and unit and unit > 0 then
        local name, quality
        local info = C_AuctionHouse.GetItemKeyInfo and C_AuctionHouse.GetItemKeyInfo(key)
        if type(info) == "table" then name, quality = str(info.itemName), info.quality end
        add(s, id, num(key.itemSuffix) or 0, unit, name, quality)
        s.lots = s.lots + (num(r.totalQuantity) or 0)
        s.count = s.count + 1
      end
    end
  end

  local function stepModern(s, now)
    if s.state == "send" then
      if ready() then
        s.mode = "browse"
        C_AuctionHouse.SendBrowseQuery(browseQuery())
        s.state, s.heardAt = "wait", now
      elseif now - s.heardAt > QUIET then
        stopScan("the auction house stopped answering")
      end
      return
    end
    if s.got and C_AuctionHouse.HasFullBrowseResults() then return finishScan() end
    if s.asked and now - s.askedAt > 10 then s.asked = false end   -- that one got lost
    if s.got and not s.asked and ready() then
      C_AuctionHouse.RequestMoreBrowseResults()
      s.asked, s.askedAt = true, now
    end
    if now - s.heardAt > QUIET then stopScan("the auction house stopped answering") end
  end

  function onBrowseUpdated()
    if not scan or scan.state ~= "wait" or game ~= "forever" then return end
    scan.prices, scan.names, scan.lots, scan.count = {}, {}, 0, 0   -- the list starts over
    addResults(scan, C_AuctionHouse.GetBrowseResults())
    dbg("the browse list arrived: %d items so far.", scan.count)
    -- A request for more that is still on its way stays asked for.
    scan.got, scan.heardAt = true, GetTime()
  end

  function onBrowseAdded(added)
    if not scan or scan.state ~= "wait" or game ~= "forever" then return end
    addResults(scan, added)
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
      if scan == s then stopScan("something went wrong (switch on /tuppence debug and try again to see what)") end
    end
    if scan then updateButton() end
  end

  local function tick()
    if not scan then ticking = false return end
    step()
    if scan then C_Timer.After(TICK, tick) else ticking = false end
  end

  function startScan()
    if scan then say("already scanning. /tuppence stop ends it.") return end
    if not canScan() then say("this game's auction house is one Tuppence can't read.") return end
    if not atAuctionHouse() then say("open an auction house first.") return end
    local market = marketHere()
    if not market then
      say("can't tell which auction house this is. Type /tuppence market horde, alliance or shared, and it will "
          .. "be remembered for this place.")
      return
    end
    local now = GetTime()
    scan = { market = market, state = "send", started = now, sentAt = now, heardAt = now, gotAt = now, askedAt = now,
             got = false, asked = false, prices = {}, names = {}, lots = 0, count = 0, index = 1, total = 0, page = 0 }
    say("scanning the %s auction house. Keep its window open.", LABEL[market])
    step()
    if scan and not ticking then
      ticking = true
      C_Timer.After(TICK, tick)
    end
  end
end

-- Our button on the game's auction window, made the first time the window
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
end

---------------------------------------------------------------------------
-- Tooltips
--
-- An item's tooltip gets a line per market that has a price for it. Each
-- tooltip gets the lines once until it's cleared.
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
    for _, m in ipairs(MARKETS) do
      local s = here[m]
      local p = s and s.p[key]
      if p then
        local age = "(" .. ago(now - s.at) .. ")"
        if isOld(s.at) then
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

  local function onTooltipSetItem(tip)
    local _, link = tip:GetItem()
    addPrices(tip, str(link))
  end

  function hookTooltips()
    local kinds = Enum and Enum.TooltipDataType
    if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and kinds and kinds.Item then
      pcall(TooltipDataProcessor.AddTooltipPostCall, kinds.Item, function(tip, data) pcall(onTooltipData, tip, data) end)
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
-- The price window (/tuppence)
--
-- A search box, a box that keeps the list to items priced at two houses or
-- more, and a table: a fixed set of rows moved through with the mouse wheel
-- or its bar, as Hopscotch's window does.
---------------------------------------------------------------------------
local toggleWindow

do
  local ROWS, ROW_HEIGHT, LEFT = 16, 20, 14
  local WHEEL_STEP = 3              -- rows per notch of the mouse wheel
  local HIGHLIGHT = "Interface\\QuestFrame\\UI-QuestTitleHighlight"
  local ARROW_UP, ARROW_DOWN = "Interface\\Buttons\\UI-ScrollBar-ScrollUpButton-Up",
                               "Interface\\Buttons\\UI-ScrollBar-ScrollDownButton-Up"
  local NOTHING = {}                -- what a row holds when it shows nothing
  local WHITE, GREEN, RED, DIM = { 1, 1, 1 }, { 0.1, 1, 0.1 }, { 1, 0.3, 0.3 }, { 0.5, 0.5, 0.5 }

  -- Left to right. align = "RIGHT" is for prices, and desc = true sorts
  -- largest first on the first click.
  local COLUMNS = {
    { key = "name", label = "Item", width = 220, font = "GameFontHighlight" },
    { key = "H", label = "Horde", width = 84, align = "RIGHT" },
    { key = "A", label = "Alliance", width = 84, align = "RIGHT" },
    { key = "S", label = "Shared", width = 84, align = "RIGHT" },
    { key = "spread", label = "Spread", width = 84, align = "RIGHT", desc = true },
    { key = "pct", label = "%", width = 56, align = "RIGHT", desc = true },
  }
  local TABLE_WIDTH = 612
  local WIDTH, HEIGHT = TABLE_WIDTH + 2 * LEFT + 22, 110 + ROWS * ROW_HEIGHT + 34

  local t = { items = {}, offset = 0, syncing = false, headers = {}, rows = {} }
  local search = ""

  -- Names the saved data doesn't have are asked of the game a few at a time.
  local asked, waiting, queue = {}, {}, {}
  local filling, refreshDue = false, false

  local function laterRefresh()
    if refreshDue then return end
    refreshDue = true
    C_Timer.After(0.5, function()
      refreshDue = false
      refreshWindow()
    end)
  end

  local function learn(key)
    local name, _, quality = itemInfo(itemString(key))
    if str(name) then
      here.names[key] = named(name, quality)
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

  -- Everything priced on this realm. An item has the text for each column
  -- (cells), the values to sort by (sort; nil is "none" and sorts last),
  -- and the colour of each price.
  local function listItems()
    local list, unnamed, total, seen = {}, {}, 0, {}
    local old = {}
    for _, m in ipairs(MARKETS) do old[m] = here[m] ~= nil and isOld(here[m].at) end
    local both = db.window.both
    for _, market in ipairs(MARKETS) do
      for key in pairs(here[market] and here[market].p or NOTHING) do
        if not seen[key] then
          seen[key] = true
          total = total + 1
          local saved, name, quality = here.names[key]
          if saved then
            quality, name = tonumber(saved:sub(1, 1)), saved:sub(2)
          else
            name = "Item " .. tostring(key)
            unnamed[#unnamed + 1] = key
          end
          local n, low, high = 0
          local price = {}
          for _, m in ipairs(MARKETS) do
            local p = here[m] and here[m].p[key]
            if p then
              price[m] = p
              n = n + 1
              if not low or p < low then low = p end
              if not high or p > high then high = p end
            end
          end
          local lower = name:lower()
          if (n >= 2 or not both) and (search == "" or lower:find(search, 1, true)) then
            local spread = n >= 2 and (high - low) or nil
            local pct = spread and math.floor(spread / low * 100 + 0.5) or nil
            local item = { key = key, tie = tostring(key), quality = quality,
                           cells = { name = name, spread = spread and coins(spread, true) or "",
                                     pct = pct and format("+%d%%", pct) or "" },
                           sort = { name = lower, spread = spread, pct = pct }, colors = {} }
            for _, m in ipairs(MARKETS) do
              local p = price[m]
              item.cells[m], item.sort[m] = p and coins(p, true) or "-", p
              if old[m] then
                item.colors[m] = DIM
              elseif spread and spread > 0 and p == low then
                item.colors[m] = GREEN
              elseif spread and spread > 0 and p == high then
                item.colors[m] = RED
              else
                item.colors[m] = WHITE
              end
            end
            list[#list + 1] = item
          end
        end
      end
    end
    return list, total, unnamed
  end

  local function sortItems()
    local s = sortOf()
    local key, desc = s.key, false
    for _, column in ipairs(COLUMNS) do
      if column.key == key then desc = (column.desc or false) ~= s.reverse end
    end
    table.sort(t.items, function(a, b)
      local x, y = a.sort[key], b.sort[key]
      if x ~= y then
        if x == nil then return false end
        if y == nil then return true end
        if desc then return x > y end
        return x < y
      end
      return a.tie < b.tie
    end)
  end

  local function draw()
    local list = t.items
    local last = math.max(0, #list - ROWS)
    t.offset = math.max(0, math.min(t.offset, last))
    for i, row in ipairs(t.rows) do
      local item = list[t.offset + i]
      row.item = item or NOTHING
      if item then
        for _, column in ipairs(COLUMNS) do row[column.key]:SetText(item.cells[column.key] or "") end
        local c = type(ITEM_QUALITY_COLORS) == "table" and item.quality and ITEM_QUALITY_COLORS[item.quality]
        if c then row.name:SetTextColor(c.r, c.g, c.b) else row.name:SetTextColor(0.6, 0.6, 0.6) end
        for _, m in ipairs(MARKETS) do
          local colour = item.colors[m]
          row[m]:SetTextColor(colour[1], colour[2], colour[3])
        end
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

  function refreshWindow()
    if not window or not window:IsShown() or not here then return end
    local list, total, unnamed = listItems()
    t.items = list
    sortItems()
    draw()
    local now, parts = time(), {}
    for _, m in ipairs(MARKETS) do
      local s = here[m]
      parts[#parts + 1] = COLOR[m] .. LABEL[m] .. "|r " .. (s and ago(now - s.at) or "never")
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
      if total == 0 then
        t.empty:SetText("Nothing scanned yet. Open an auction house and press Scan, or type /tuppence scan.")
      elseif search ~= "" then
        t.empty:SetText("Nothing matches.")
      else
        t.empty:SetText(format("No item has a price at two auction houses yet. Untick the box to see all %s.",
                               commas(total)))
      end
      t.empty:Show()
    end
    window.both:SetChecked(db.window.both)
    if #unnamed > 0 then wantNames(unnamed) end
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

    window.status = window:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    window.status:SetPoint("TOPLEFT", LEFT, -34)
    window.status:SetJustifyH("LEFT")

    window.both = CreateFrame("CheckButton", nil, window, "UICheckButtonTemplate")
    window.both:SetSize(24, 24)
    window.both:SetPoint("TOPLEFT", LEFT - 4, -54)
    local bothLabel = window.both:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    bothLabel:SetPoint("LEFT", window.both, "RIGHT", 2, 1)
    bothLabel:SetText("Only items priced at two auction houses or more")
    window.both:SetScript("OnClick", function(self)
      db.window.both = self:GetChecked() and true or false
      t.offset = 0
      refreshWindow()
    end)

    window.search = CreateFrame("EditBox", "TuppenceWindowSearch", window, "SearchBoxTemplate")
    window.search:SetSize(180, 20)
    window.search:SetPoint("TOPRIGHT", -18, -56)
    window.search:SetAutoFocus(false)
    window.search:SetMaxLetters(40)
    -- Hooked, not set: the box's own script shows its hint and its clear button.
    window.search:HookScript("OnTextChanged", function(self)
      local text = strtrim(self:GetText() or ""):lower()
      if text == search then return end
      search = text
      t.offset = 0
      refreshWindow()
    end)

    local top = -84
    local x = 0
    for _, column in ipairs(COLUMNS) do
      column.x = x
      x = x + column.width
      local right = column.align == "RIGHT"
      local header = CreateFrame("Button", nil, window)
      header:SetSize(column.width, 18)
      header:SetPoint("TOPLEFT", LEFT + column.x, top)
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
        t.offset = 0
        refreshWindow()
      end)
      t.headers[column.key] = header
    end
    local rule = window:CreateTexture(nil, "ARTWORK")
    rule:SetColorTexture(1, 0.82, 0, 0.25)
    rule:SetSize(TABLE_WIDTH, 1)
    rule:SetPoint("TOPLEFT", LEFT, top - 18)

    t.frame = CreateFrame("Frame", nil, window)
    t.frame:SetPoint("TOPLEFT", LEFT, top - 20)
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
      -- The item's own tooltip, which carries the three price lines.
      row:SetScript("OnEnter", function(self)
        if self.item == NOTHING then return end
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        pcall(GameTooltip.SetHyperlink, GameTooltip, itemString(self.item.key))
      end)
      row:SetScript("OnLeave", function() GameTooltip:Hide() end)
      t.rows[i] = row
    end

    t.empty = t.frame:CreateFontString(nil, "ARTWORK", "GameFontDisable")
    t.empty:SetPoint("TOP", 0, -40)
    t.empty:SetWidth(460)
    t.empty:Hide()

    t.bar = CreateFrame("Slider", nil, window)
    t.bar:SetPoint("TOPLEFT", t.frame, "TOPRIGHT", 4, 0)
    t.bar:SetSize(16, ROWS * ROW_HEIGHT)
    t.bar:SetOrientation("VERTICAL")
    t.bar:EnableMouse(true)
    t.bar:SetThumbTexture("Interface\\Buttons\\UI-ScrollBar-Knob")
    local knob = t.bar:GetThumbTexture()
    if type(knob) == "table" then   -- cut to the size the game's own scroll bars use
      knob:SetSize(16, 24)
      knob:SetTexCoord(0.2, 0.8, 0.125, 0.875)
    end
    t.bar:SetValueStep(1)
    t.bar:SetObeyStepOnDrag(true)
    local track = t.bar:CreateTexture(nil, "BACKGROUND")
    track:SetAllPoints()
    track:SetColorTexture(0, 0, 0, 0.35)
    t.bar:SetScript("OnValueChanged", function(_, value)
      if t.syncing then return end
      t.offset = math.floor(value + 0.5)
      draw()
    end)

    window.count = window:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    window.count:SetPoint("BOTTOMLEFT", LEFT, 12)
    local foot = window:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    foot:SetPoint("BOTTOMRIGHT", -LEFT, 12)
    foot:SetText("Prices are the lowest buyout for one. Click a heading to sort.")

    window:SetScript("OnShow", refreshWindow)
  end

  function toggleWindow()
    if not window then build() end
    if window:IsShown() then window:Hide() else window:Show() end
  end
end

---------------------------------------------------------------------------
-- Settings page (Options > AddOns > Tuppence)
---------------------------------------------------------------------------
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

  page.tip = box(-70, "Prices on item tooltips",
                 "A line for each auction house that has a price for the item, with how long ago it was scanned.",
                 function(on) db.tip = on end)

  page.days = CreateFrame("EditBox", nil, page, "InputBoxTemplate")
  page.days:SetSize(34, 20)
  page.days:SetPoint("TOPLEFT", 24, -128)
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

  page.debug = box(-170, "Debug messages",
                   "Print what Tuppence sees at an auction house, in grey, in your chat window. Same as "
                   .. "/tuppence debug. Stays on until you switch it off.",
                   function(on) switchDebug(on) end)

  page:SetScript("OnShow", function()
    page.tip:SetChecked(db.tip)
    page.days:SetText(tostring(db.oldDays))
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
-- Commands
---------------------------------------------------------------------------
local HELP = {
  "/tuppence  -  open or close the price window",
  "/tuppence scan  -  read the prices of the auction house you have open (the Scan button does the same)",
  "/tuppence stop  -  stop a scan; nothing is saved",
  "/tuppence market horde, alliance, shared or auto  -  say which auction house this place is, if Tuppence has it wrong",
  "/tuppence status  -  what has been scanned on this realm, and when",
  "/tuppence old 3  -  how many days before a price turns grey",
  "/tuppence forget horde, alliance, shared or all  -  drop this realm's prices",
  "/tuppence settings  -  open the settings page",
  "/tuppence debug  -  print what Tuppence sees at an auction house",
  "Options > AddOns > Tuppence has the tooltip switch, the days and the debug switch.",
}

local function status()
  local now = time()
  for _, m in ipairs(MARKETS) do
    local s = here[m]
    if s then
      local n = 0
      for _ in pairs(s.p) do n = n + 1 end
      say("%s: %s, scanned %s", LABEL[m], plural(n, "item", "items"), ago(now - s.at))
    else
      say("%s: not scanned yet", LABEL[m])
    end
  end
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
  if refreshWindow then refreshWindow() end
end

SLASH_TUPPENCE1 = "/tuppence"
SLASH_TUPPENCE2 = "/tup"
SlashCmdList.TUPPENCE = function(msg)
  if not (db and here) then
    say("didn't finish loading. Try /reload, and check for errors.")
    return
  end
  local word, rest = strtrim(msg or ""):match("^(%S*)%s*(.-)$")
  word, rest = word:lower(), rest:lower()
  if word == "" then
    toggleWindow()
  elseif word == "scan" then
    startScan()
  elseif word == "stop" then
    if not stopScan() then say("no scan is running.") end
  elseif word == "market" then
    setMarket(rest)
  elseif word == "status" then
    status()
  elseif word == "old" then
    setOldDays(rest)
  elseif word == "forget" then
    forget(rest)
  elseif word == "settings" or word == "options" then
    openSettings()
  elseif word == "debug" then
    switchDebug(not debugging)
  elseif word == "help" then
    for _, line in ipairs(HELP) do say(line) end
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
                     "GET_ITEM_INFO_RECEIVED" }) do
  pcall(events.RegisterEvent, events, e)   -- each game knows only some of these
end
events:SetScript("OnEvent", function(self, event, arg1)
  if event == "ADDON_LOADED" then
    if arg1 ~= ADDON then return end
    TuppenceDB = type(TuppenceDB) == "table" and TuppenceDB or {}
    db = TuppenceDB
    tidy()
    debugging = db.debug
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
    if debugging then say("debug is on. /tuppence debug or the settings page switches it off.") end
  elseif not here then
    return
  elseif event == "AUCTION_HOUSE_SHOW" then
    shownByEvent = true
    ensureButton()
    updateButton()
    if debugging then tellWhere() end
  elseif event == "AUCTION_HOUSE_CLOSED" then
    shownByEvent = false
    stopScan("the auction window closed")
  elseif event == "AUCTION_ITEM_LIST_UPDATE" then
    onListUpdate()
  elseif event == "AUCTION_HOUSE_BROWSE_RESULTS_UPDATED" then
    onBrowseUpdated()
  elseif event == "AUCTION_HOUSE_BROWSE_RESULTS_ADDED" then
    onBrowseAdded(arg1)
  elseif event == "AUCTION_HOUSE_BROWSE_FAILURE" then
    stopScan("the auction house refused the search")
  elseif event == "GET_ITEM_INFO_RECEIVED" then
    onItemInfo(arg1)
  end
end)

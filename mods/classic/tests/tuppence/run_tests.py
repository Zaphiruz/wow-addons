"""Runs Tuppence.lua against a small fake WoW API. Usage: python run_tests.py path/to/Tuppence.lua"""
import pathlib
import sys
from lupa import lua51

ADDON = open(sys.argv[1], encoding="utf-8").read()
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

---------------------------------------------------------------------------
-- Items
---------------------------------------------------------------------------
ITEMS = {}
SUFFIX = { [845] = "of the Bear", [589] = "of the Monkey" }
function item(id, name, quality, cached) ITEMS[id] = { name = name, quality = quality or 1, cached = cached ~= false } end
item(2589, "Linen Cloth"); item(14047, "Runecloth"); item(4338, "Mageweave Cloth")
item(12359, "Thorium Bar"); item(12360, "Arcanite Bar", 2); item(9778, "Bandit Buckler", 2)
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
Enum = { TooltipDataType = { Item = 0, Spell = 1, Unit = 2 }, PlayerInteractionType = { Auctioneer = 21 } }
C_PlayerInteractionManager = { IsInteractingWithNpcOfType = function(t) return ahOpen and t == 21 end }

---------------------------------------------------------------------------
-- The auction house. A lot is { id, count, buyout, suffix }.
---------------------------------------------------------------------------
auctions = {}
function lot(id, count, buyout, suffix) return { id = id, count = count, buyout = buyout, suffix = suffix } end
lag = 0.5            -- seconds the house takes to answer
answering = true

-- Classic Era: one search at a time, 50 lots to a page, or the whole house
-- in one go once every 15 minutes.
queries, listed, listTotal = {}, {}, 0
busyUntil, allAt = 0, 0
function CanSendAuctionQuery()
  local can = ahOpen and now >= busyUntil
  return can, can and now >= allAt
end
function QueryAuctionItems(text, minLevel, maxLevel, page, usable, rarity, getAll, exact, filter)
  local can, canAll = CanSendAuctionQuery()
  local sent = can and (not getAll or canAll)
  table.insert(queries, { text = text, page = page, getAll = getAll and true or false, rarity = rarity,
                          usable = usable, exact = exact, filter = filter, sent = sent })
  if not sent then return end       -- the game drops a search it isn't ready for
  busyUntil = math.huge
  if getAll then allAt = now + 900 end
  if not answering then return end
  local snapshot = {}
  for i, a in ipairs(auctions) do snapshot[i] = a end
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
         a.bid or 1, 0, a.buyout or 0, 0, nil, nil, "Seller", nil, 0, a.id, known
end
function GetAuctionItemLink(kind, i)
  local a = listed[i]
  if a and ITEMS[a.id] and ITEMS[a.id].cached then return link(a.id, a.suffix) end
end

-- Forever: the browse list gives one line per item with its lowest price,
-- a batch at a time, and every message has to wait for the throttle.
browse = { sent = {}, all = nil, given = 0, more = 0, dropped = 0, readyAt = 0, fail = false, batch = 500 }
local function aggregate()
  local byKey, list = {}, {}
  for _, a in ipairs(auctions) do
    if (a.buyout or 0) > 0 then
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
function forever()
  modern = true
  QueryAuctionItems, CanSendAuctionQuery, GetNumAuctionItems, GetAuctionItemInfo, GetAuctionItemLink = nil
  C_Item = { GetItemInfo = GetItemInfo }
  GetItemInfo = nil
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
      table.insert(browse.sent, q)
      if not ready() then browse.dropped = browse.dropped + 1; return end
      browse.readyAt = now + 1
      if not answering then return end
      local all = aggregate()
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
        return { itemID = key.itemID, itemName = itemName(key.itemID, key.itemSuffix), quality = it.quality, isCommodity = false }
      end
    end,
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
                           value = 0, low = 0, high = 0, color = false }, widgetMT)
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
    self.text = t
    if self.scripts.OnEnterPressed then self.scripts.OnEnterPressed(self) end
  end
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
  function w:Hide() self.shown = false; if self.scripts.OnHide then self.scripts.OnHide(self) end end
  function w:SetShown(v) if v then self:Show() else self:Hide() end end
  function w:IsShown() return self.shown end
  function w:SetEnabled(v) self.enabled = not not v end
  function w:IsEnabled() return self.enabled end
  function w:GetParent() return self.parent end
  function w:GetName() return self.name end
  function w:CreateFontString(n) return widget("FontString", n, self) end
  function w:CreateTexture(n) return widget("Texture", n, self) end
  function w:SetTextColor(r, g, b) self.color = { r, g, b } end
  function w:SetChecked(v) self.checked = not not v end
  function w:GetChecked() return self.checked end
  function w:RegisterEvent(e)
    if (modern and e == "AUCTION_ITEM_LIST_UPDATE") or (not modern and e:find("^AUCTION_HOUSE_BROWSE")) then
      error("Attempt to register unknown event \"" .. e .. "\"")
    end
    events[e] = self
  end
  function w:ClearAllPoints() self.points = {} end
  function w:SetPoint(p, rel, rp, x, y) table.insert(self.points, { p, rel, rp, x, y }) end
  function w:StartMoving() self.moving = true end
  function w:StopMovingOrSizing() self.moving = false end
  function w:Click()
    if not self.enabled then return end
    if self.kind == "CheckButton" then self.checked = not self.checked end
    if self.scripts.OnClick then self.scripts.OnClick(self, "LeftButton") end
  end
  return w
end
UIParent = widget("Frame", "UIParent")
function CreateFrame(kind, name, parent, template)
  local w = widget(kind, name, parent)
  if template and template:find("BasicFrameTemplate") then
    w.TitleText = widget("FontString", nil, w)
    w.CloseButton = widget("Button", nil, w)
  end
  -- The game's search box has its own script for typing: it hides the grey
  -- hint and shows the clear button. An addon must hook it, not replace it.
  if template == "SearchBoxTemplate" then
    w.Instructions = widget("FontString", nil, w)
    w.scripts.OnTextChanged = function(self) self.templateSaw = self.text end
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
  if not _G[name] then setGlobal(name, widget("Frame", name)) end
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
  postCalls[kind] = postCalls[kind] or {}; table.insert(postCalls[kind], fn) end }
local function makeTip(name)
  local t = widget("GameTooltip", name)
  t.lines, t.link, t.shown = {}, nil, false
  function t:AddLine(text) table.insert(self.lines, text) end
  function t:AddDoubleLine(left, right) table.insert(self.lines, left .. "  " .. right) end
  function t:ClearLines() self.lines = {}; self.link = nil; self:RunHooks("OnTooltipCleared") end
  function t:GetItem() if self.link then return (self.lines[1]), self.link end end
  function t:Show() self.shown = true end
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
function plain(s) return (tostring(s):gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "")) end
-- A tooltip's lines after the first, without colour codes.
function tipOf(t) local l = {} for i = 2, #t.lines do l[#l+1] = plain(t.lines[i]) end return table.concat(l, "\n") end
function hoverItem(id, suffix, opts) showItem(GameTooltip, link(id, suffix), opts); return tipOf(GameTooltip) end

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
-- Press Scan and let it run.
function scan(seconds) local o = cmd("scan"); advance(seconds or 30); return o end
-- Saved data as a finished scan leaves it. markets = { H = { [item] = price, ago = seconds }, ... }
function seed(markets, key)
  local r = { names = {} }
  for m, t in pairs(markets) do
    local p, n = {}, 0
    for k, v in pairs(t) do
      if k ~= "ago" then
        p[k] = v
        n = n + 1
        local id, suffix = tonumber(k), 0
        if not id then id, suffix = tonumber(k:match("^(%d+)")), tonumber(k:match(":(%d+)$")) end
        if ITEMS[id] then r.names[k] = ITEMS[id].quality .. itemName(id, suffix) end
      end
    end
    r[m] = { at = time() - (t.ago or 3600), n = n, p = p }
  end
  return { v = 1, realms = { [key or "era|Whitemane"] = r } }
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
THREE = { H = { [14047] = 420, [12359] = 6100, [2589] = 20, ago = 2 * 3600 },
          A = { [14047] = 375, [12359] = 6450, ago = 30 * 3600 },
          S = { [14047] = 900, ago = 6 * 86400 } }
'''

SCENARIOS = {
# ---- loading ----
"first login makes the saved settings": r'''
  login(nil)
  local d = TuppenceDB
  ok(d.v == 1 and d.debug == false and d.tip == true and d.oldDays == 3, "defaults")
  ok(type(d.realms) == "table" and type(d.places) == "table" and type(d.window) == "table", "tables")
  ok(d.window.both == true, "the two-markets box starts ticked")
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
  ok(hoverItem(14047) == "Horde  4s 20c  (2 hours ago)", tipOf(GameTooltip))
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
  TuppenceDB.window.both = false
  cmd("")
  ok(rows():find("Item 7777", 1, true), rows())
  advance(3)
  ok(realm().names[7777] == "1Mystery Meat", "named once the game knows it")
  ok(rows():find("Mystery Meat", 1, true) and not rows():find("Item 7777", 1, true), rows())
''',
"a big house is read over several frames": r'''
  login(nil)
  local lots = {}
  for i = 1, 20000 do lots[i] = lot(10000 + i, 1, 100 + i) end
  openAH("org", lots)
  cmd("scan")
  advance(1.25)      -- the answer is in and the reading has been going for a few frames
  ok(realm() == nil or realm().H == nil, "not finished in one go")
  ok(TuppenceScanButton:GetText():find("^Stop %(%d+%%%)$"), TuppenceScanButton:GetText())
  advance(10)
  ok(count(realm().H.p) == 20000 and realm().H.n == 20000, "all read")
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
  ok(t == "Horde  4s 20c  (2 hours ago)\nAlliance  3s 75c  (yesterday)\nShared  9s  (6 days ago)", t)
  t = hoverItem(12359)
  ok(t == "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)", "a house without the item has no line: " .. t)
  ok(hoverItem(4338) == "", "an item never seen gets nothing")
''',
"a price older than three days is grey": r'''
  login(seed(THREE))
  hoverItem(14047)
  local l = GameTooltip.lines
  ok(l[4]:find("^|cff808080Shared") and not l[4]:find("|cffffd700") and not l[4]:find("|cffc7c7cf"), "Shared is grey all through: " .. l[4])
  ok(not l[2]:find("^|cff808080") and not l[3]:find("^|cff808080"), "the fresh ones aren't")
''',
"the number of days before a price is grey can be changed": r'''
  login(seed(THREE))
  local o = cmd("old 1")
  ok(o:find("1 day"), o)
  hoverItem(14047)
  ok(GameTooltip.lines[3]:find("^|cff808080Alliance"), "a day and a quarter old is grey now")
  ok(TuppenceDB.oldDays == 1, "saved")
  ok(cmd("old 0"):find("1 to 60") and cmd("old lots"):find("1 to 60") and TuppenceDB.oldDays == 1, "only sensible numbers")
  cmd("old 10")
  hoverItem(14047)
  ok(not GameTooltip.lines[4]:find("^|cff808080"), "six days isn't old at ten")
''',
"coins and ages are worded plainly": r'''
  login(seed({ H = { [2589] = 1234567, ago = 30 }, A = { [2589] = 10000, ago = 5 * 60 }, S = { [2589] = 5, ago = 3600 } }))
  ok(hoverItem(2589) == "Horde  123g 45s 67c  (just now)\nAlliance  1g  (5 min ago)\nShared  5c  (1 hour ago)", tipOf(GameTooltip))
''',
"a suffixed item's tooltip shows that suffix's price": r'''
  login(seed({ H = { ["9778:845"] = 5000, ["9778:589"] = 9000 } }))
  ok(hoverItem(9778, 845) == "Horde  50s  (1 hour ago)", tipOf(GameTooltip))
  ok(hoverItem(9778, 589) == "Horde  90s  (1 hour ago)", tipOf(GameTooltip))
  ok(hoverItem(9778) == "", "the plain item has none")
  GameTooltip.GetItem = nil          -- a tooltip that only hands over its data
  ok(hoverItem(9778, 845) == "Horde  50s  (1 hour ago)", "the suffix is read from the data's link: " .. tipOf(GameTooltip))
''',
"the lines are added once, and links in chat get them too": r'''
  login(seed(THREE))
  hoverItem(12359)
  for _, fn in ipairs(postCalls[Enum.TooltipDataType.Item]) do fn(GameTooltip, { id = 12359, hyperlink = link(12359) }) end
  ok(#GameTooltip.lines == 3, "once: " .. #GameTooltip.lines)
  showItem(ItemRefTooltip, link(12359))
  ok(tipOf(ItemRefTooltip) == "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)", tipOf(ItemRefTooltip))
''',
"a game that tells the addon about an item twice gets the lines once": r'''
  bothHooks = true
  login(seed(THREE))
  ok(hoverItem(12359) == "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)", tipOf(GameTooltip))
  ok(hoverItem(14047):find("Shared") and #GameTooltip.lines == 4, "and again on the next item")
''',
"a tooltip that only gives the item's number still gets its lines": r'''
  login(seed(THREE))
  GameTooltip.GetItem = nil
  ok(hoverItem(12359, nil, { noLink = true }) == "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)", tipOf(GameTooltip))
''',
"a game without the tooltip data hook still gets the lines": r'''
  TooltipDataProcessor = nil
  login(seed(THREE))
  ok(hoverItem(12359) == "Horde  61s  (2 hours ago)\nAlliance  64s 50c  (yesterday)", tipOf(GameTooltip))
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
  ok(t == "Horde  17g 39s 99c  (1 hour ago)", "the recipe's own price, and no Shared line: " .. t)
  t = hoverItem(13447)
  ok(t == "Horde  59s 89c  (1 hour ago)\nShared  5g 99s 99c  (1 hour ago)", "the elixir keeps its own: " .. t)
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
"the box for items at two houses can be unticked to list everything": r'''
  login(seed(THREE))
  cmd("")
  local w = TuppenceWindow
  ok(w.both.checked == true, "ticked")
  w.both:Click()
  ok(rows() == "Runecloth | 4s 20c | 3s 75c | 9s | 5s 25c | +140%\nThorium Bar | 61s | 64s 50c | - | 3s 50c | +6%\nLinen Cloth | 20c | - | - |  | ", rows())
  ok(w.count:GetText() == "3 items" and TuppenceDB.window.both == false, "counted and saved")
  login(TuppenceDB)
  cmd("")
  ok(TuppenceWindow.both.checked == false and rows():find("Linen Cloth"), "still unticked next time")
''',
"typing in the search box finds items by name": r'''
  login(seed(THREE))
  cmd("")
  local w = TuppenceWindow
  w.both:Click()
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
  w.both:Click()
  local function names()
    local t = {}
    for line in (rows() .. "\n"):gmatch("(.-)\n") do t[#t + 1] = line:match("^(.-) |") end
    return table.concat(t, ", ")
  end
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
  ok(rows() == "" and plain(w.table.empty:GetText()):find("two auction houses") and plain(w.table.empty:GetText()):find("Untick"), w.table.empty:GetText())
  w.both:Click()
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
  ok(tipOf(GameTooltip) == "Horde  50s  (1 hour ago)\nAlliance  60s  (1 hour ago)", tipOf(GameTooltip))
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

# ---- commands and settings ----
"/tuppence help lists every command, and an unknown word says so": r'''
  login(nil)
  local o = cmd("help")
  for _, w in ipairs({ "scan", "stop", "market", "status", "old", "forget", "settings", "debug" }) do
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
  ok(GameTooltip.lines[3]:find("^|cff808080Alliance"), "and used")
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

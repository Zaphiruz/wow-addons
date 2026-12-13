"""Runs Plunder.lua against a small fake WoW API. Usage: python run_tests.py path/to/Plunder.lua"""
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

-- The addon calls the game under pcall, which would swallow an error raised
-- here. So when it does something the game punishes, that is remembered and
-- the scenario fails at its end.
violations = {}
function must(cond, msg) if not cond then table.insert(violations, msg); error(msg, 2) end end

-- Which game: 11509 is Classic Era, 16001 is Forever.
tocVersion = 11509
function GetBuildInfo() return "1.15.9", "60000", "Nov 1 2026", tocVersion end

-- The game's own words.
LOOT_ITEM_SELF = "You receive loot: %s."
LOOT_ITEM_SELF_MULTIPLE = "You receive loot: %sx%d."
LOOT_ITEM = "%s receives loot: %s."
LOOT_ITEM_MULTIPLE = "%s receives loot: %sx%d."
LOOT_ITEM_CREATED_SELF = "You create: %s."
YOU_LOOT_MONEY = "You loot %s"
GOLD_AMOUNT, SILVER_AMOUNT, COPPER_AMOUNT = "%d Gold", "%d Silver", "%d Copper"
LOOT_MONEY_SPLIT = "Your share of the loot is %s."
LOCKED = "Locked"
ERR_INV_FULL = "Inventory is full."
ERR_ITEM_MAX_COUNT = "You can't carry any more of those items."
ERR_TRADE_COMPLETE = "Trade complete."

-- Hidden values (Forever).
SECRET = setmetatable({}, { __index = function() error("read a secret value") end })
function issecretvalue(v) return rawequal(v, SECRET) end

-- You, your group, and what you're doing.
ME = "Player-1-00000001"
units = { player = { name = "Zaphiruz", guid = ME } }
function UnitGUID(u) local x = units[u]; if x then return x.guid end end
function UnitName(u) local x = units[u]; if x then return x.name, x.second end end
grouped, raid, fighting, dead, casting, channeling = false, false, false, false, nil, nil
function IsInGroup() return grouped or raid end
function IsInRaid() return raid end
function InCombatLockdown() return fighting end
function UnitIsDeadOrGhost(u) return dead end
function UnitCastingInfo(u) return casting end
function UnitChannelInfo(u) return channeling end

-- Settings the game keeps, and the key that flips auto loot for one corpse.
cvars = { autoLootDefault = "1" }
function GetCVar(n) return cvars[n] end
function GetCVarBool(n) return cvars[n] == "1" end
function SetCVar(n, v) cvars[n] = tostring(v) end
shift = false
function IsModifiedClick(action) assert(action == "AUTOLOOTTOGGLE", "asked about another key: " .. tostring(action)); return shift end

-- Items the game knows. class / sub are the game's numbers: armor is 4
-- (cloth 1, leather 2, mail 3), weapons 2, trade goods 7, recipes 9,
-- miscellaneous 15 (mounts 5). bind: 1 is bind on pickup, 2 bind on equip.
items = {
  [2589] = { name = "Linen Cloth", quality = 1, class = 7, sub = 5 },
  [101] = { name = "Silk Mantle", quality = 2, class = 4, sub = 1, equip = "INVTYPE_SHOULDER", bind = 2 },
  [102] = { name = "Rough Hide Belt", quality = 2, class = 4, sub = 2, equip = "INVTYPE_WAIST", bind = 2 },
  [103] = { name = "Warden's Cloak", quality = 2, class = 4, sub = 1, equip = "INVTYPE_CLOAK", bind = 2 },
  [104] = { name = "Band of Tides", quality = 2, class = 4, sub = 0, equip = "INVTYPE_FINGER", bind = 2 },
  [105] = { name = "Stonecutter Axe", quality = 3, class = 2, sub = 1, equip = "INVTYPE_2HWEAPON", bind = 2 },
  [106] = { name = "Deepfathom Girdle", quality = 3, class = 4, sub = 3, equip = "INVTYPE_WAIST", bind = 1 },
  [107] = { name = "Recipe: Elixir of Tides", quality = 2, class = 9, sub = 6 },
  [108] = { name = "Whistle of the Ram", quality = 3, class = 15, sub = 5 },
  [109] = { name = "Edge of the Ancients", quality = 5, class = 2, sub = 7, equip = "INVTYPE_WEAPON", bind = 1 },
  [110] = { name = "Bloodvine", quality = 2, class = 7, sub = 9 },
  [111] = { name = "Greenleaf Vest", quality = 2, class = 4, sub = 2, equip = "INVTYPE_CHEST", bind = 1 },
  [112] = { name = "Worn Dagger", quality = 0, class = 2, sub = 15, equip = "INVTYPE_WEAPON" },
  [113] = { name = "Glowing Shard", quality = 4, class = 7, sub = 12 },
  [200] = { name = "Big-mouth Clam", quality = 1, class = 15, sub = 0 },
  [201] = { name = "Iron Lockbox", quality = 2, class = 15, sub = 0 },
  [202] = { name = "Heavy Crate", quality = 1, class = 15, sub = 0 },
}
COLORS = { [0] = "9d9d9d", "ffffff", "1eff00", "0070dd", "a335ee", "ff8000" }
function link(id)
  local it = items[id]
  return "|cff" .. COLORS[it.quality] .. "|Hitem:" .. id .. "::::::::60:::::::|h[" .. it.name .. "]|h|r"
end
uncached = {}  -- item IDs the game hasn't loaded yet
local function idOf(x) return type(x) == "number" and x or tonumber(tostring(x):match("item:(%d+)")) end
C_Item = {
  GetItemInfo = function(x)
    local id = idOf(x)
    local it = items[id]
    if not it or uncached[id] then return end
    return it.name, link(id), it.quality, 20, 15, "type", "subtype", 20, it.equip or "", 134400, 100, it.class, it.sub, it.bind or 0
  end,
  GetItemInfoInstant = function(x)
    local id = idOf(x)
    local it = items[id]
    if not it then return end
    return id, "type", "subtype", it.equip or "", 134400, it.class, it.sub
  end,
}

-- Loot. A slot: kind (1 item, 2 coins, 0 nothing), name, quality, and why it
-- can't be taken: locked (not yours to take), bop (asks first), full (bags
-- are full), stays (the game just doesn't hand it over).
loot, looted, asked, lootOpen = {}, {}, {}, false
function GetNumLootItems() return #loot end
function GetLootSlotType(i) local s = loot[i]; return (s and not s.taken) and s.kind or 0 end
function GetLootSlotInfo(i)
  local s = loot[i]
  if s and not s.taken then return 134400, s.name, s.count or 1, nil, s.quality or 1, s.locked or false end
end
function LootSlot(i)
  local s = loot[i]
  must(lootOpen, "took loot with nothing open")
  if not s or s.taken then return end
  table.insert(asked, s.name)
  must(not s.locked, "tried to take a locked slot: " .. s.name)
  if s.bop then fire("LOOT_BIND_CONFIRM", i) return end
  if s.full then fire("UI_ERROR_MESSAGE", 1, ERR_INV_FULL) return end
  if s.stays then return end
  s.taken = true
  table.insert(looted, s.name)
end
function left() local n = 0 for _, s in ipairs(loot) do if not s.taken and s.kind ~= 0 then n = n + 1 end end return n end
function closeLoot() lootOpen = false; LootFrame.shown = false; loot = {}; fire("LOOT_CLOSED") end
-- You open a corpse (or a container). The game says whether it will auto
-- loot it: its Auto Loot setting, flipped by the key. hold = true keeps the
-- loot open even when everything was taken, as it is until the server answers.
function corpse(slots, o)
  o = o or {}
  loot, lootOpen = slots, true
  local auto = o.auto
  if auto == nil then auto = (cvars.autoLootDefault == "1") ~= shift end
  fire("LOOT_READY", auto)
  LootFrame.shown = true
  fire("LOOT_OPENED", auto, o.fromItem or false)
  if left() == 0 and not o.hold then closeLoot() end
end
coins, cloth = function() return { kind = 2, name = "12 Copper" } end, function() return { kind = 1, name = "Linen Cloth" } end

-- Master loot.
Enum = { LootMethod = { Freeforall = 0, Roundrobin = 1, Masterlooter = 2, Group = 3, Needbeforegreed = 4 },
         TooltipDataType = { Item = 0, Spell = 1, Macro = 25 },
         PlayerInteractionType = { TradePartner = 1, Merchant = 5, Banker = 8, GuildBanker = 10, MailInfo = 17, Auctioneer = 21 } }
lootMethod, threshold = 3, 2
C_PartyInfo = { GetLootMethod = function() return lootMethod end }
function GetLootThreshold() return threshold end

-- Bags. bags[bag][slot] = { id, hasLoot, locked (a lockbox nobody has picked),
-- contents (loot slots), stuck (using it does nothing) }.
bags = { [0] = {}, {}, {}, {}, {} }
used = {}
windowOpen = nil
secretBags = false  -- "all": the game hides what a slot holds; "fields": it hides each thing about it
function put(bag, slot, o) o.name = items[o.id].name; bags[bag][slot] = o end
C_Container = {
  GetContainerNumSlots = function(bag) return bags[bag] and 16 or 0 end,
  GetContainerItemInfo = function(bag, slot)
    local it = bags[bag] and bags[bag][slot]
    if secretBags == "all" then return SECRET end
    if secretBags == "fields" then return { itemID = SECRET, hasLoot = SECRET, stackCount = SECRET } end
    if it then
      return { itemID = it.id, hasLoot = it.hasLoot == true, isLocked = false, hyperlink = link(it.id),
               stackCount = it.count or 1, itemName = it.name, quality = items[it.id].quality }
    end
  end,
  UseContainerItem = function(bag, slot)
    local it = bags[bag] and bags[bag][slot]
    must(it, "used an empty bag slot")
    must(it.hasLoot, "used something that isn't a container: " .. it.name)
    must(not it.locked, "tried to open a locked lockbox: " .. it.name)
    must(not fighting, "used a bag item in a fight")
    must(not dead, "used a bag item while dead")
    must(not casting and not channeling, "used a bag item while casting")
    must(not windowOpen, "used a bag item with the " .. tostring(windowOpen) .. " window open: that sells, banks or sends it")
    must(not lootOpen, "used a bag item while looting")
    table.insert(used, it.name)
    if it.stuck then return end
    if (it.count or 1) > 1 then it.count = it.count - 1 else bags[bag][slot] = nil end
    corpse(it.contents or { { kind = 1, name = "Small Pearl" } }, { auto = cvars.autoLootDefault == "1", fromItem = true, hold = it.hold })
    fire("BAG_UPDATE_DELAYED")
  end,
}
WINDOWS = { vendor = { "MERCHANT_SHOW", "MERCHANT_CLOSED" }, bank = { "BANKFRAME_OPENED", "BANKFRAME_CLOSED" },
            mail = { "MAIL_SHOW", "MAIL_CLOSED" }, auction = { "AUCTION_HOUSE_SHOW", "AUCTION_HOUSE_CLOSED" } }
-- What the game answers when asked whether you are at a vendor, a mailbox
-- and so on. It has no answer for a trade: that is with a player.
KINDS = { vendor = "Merchant", bank = "Banker", mail = "MailInfo", auction = "Auctioneer" }
asks = 0
C_PlayerInteractionManager = {
  IsInteractingWithNpcOfType = function(kind)
    asks = asks + 1
    must(type(kind) == "number", "asked about a kind of window that isn't a number")
    return windowOpen ~= nil and Enum.PlayerInteractionType[KINDS[windowOpen] or ""] == kind
  end,
}
function openWindow(w) windowOpen = w; fire(WINDOWS[w][1]) end
function closeWindow(w) windowOpen = nil; fire(WINDOWS[w][2]) end

-- Group rolls. rollItems[rollID] = { id, canNeed, canGreed, canDE }.
rollItems, rolled, confirmed, popupsHidden = {}, {}, {}, {}
function GetLootRollItemInfo(r)
  local x = rollItems[r]
  if not x then return end
  local it = items[x.id]
  return 134400, it.name, 1, it.quality, it.bind == 1, x.canNeed ~= false, x.canGreed ~= false, x.canDE == true
end
function GetLootRollItemLink(r) local x = rollItems[r]; return x and link(x.id) end
function RollOnLoot(r, t)
  must(rolled[r] == nil, "rolled twice on one item")
  rolled[r] = t
  if items[rollItems[r].id].bind == 1 and t > 0 then fire("CONFIRM_LOOT_ROLL", r, t, 0) end
end
function ConfirmLootRoll(r, t) confirmed[r] = t end
function StaticPopup_Hide(which) table.insert(popupsHidden, which) end
function startRoll(r, id, o)
  o = o or {}
  o.id = id
  rollItems[r] = o
  fire("START_LOOT_ROLL", r, 60000)
end
ROLLS = { [0] = "pass", "need", "greed", "disenchant" }
function rolledAs(r) return rolled[r] and ROLLS[rolled[r]] or "nothing" end

-- Chat.
said, blocked, lockdown = {}, {}, false
C_ChatInfo = {
  SendChatMessage = function(msg, chatType, lang, target)
    must(#msg <= 255, "message too long: " .. #msg)
    if lockdown then table.insert(blocked, msg); return end
    table.insert(said, chatType .. (target and (":" .. target) or "") .. ": " .. msg)
  end,
  InChatMessagingLockdown = function() return lockdown end,
}
function getLoot(id, count) fire("CHAT_MSG_LOOT", count and format(LOOT_ITEM_SELF_MULTIPLE, link(id), count) or format(LOOT_ITEM_SELF, link(id)), "", "", "", "Zaphiruz") end
function theyLoot(who, id, count) fire("CHAT_MSG_LOOT", count and format(LOOT_ITEM_MULTIPLE, who, link(id), count) or format(LOOT_ITEM, who, link(id)), "", "", "", who) end

-- Trades. Each side's seven slots hold { id, count, enchant }; the seventh
-- is "will not be traded".
theirs, mine, theirMoney, myMoney = {}, {}, 0, 0
function GetTradeTargetItemInfo(i) local x = theirs[i]; if x then return items[x.id].name, 134400, x.count or 1, items[x.id].quality, true, x.enchant, x.id end end
function GetTradePlayerItemInfo(i) local x = mine[i]; if x then return items[x.id].name, 134400, x.count or 1, items[x.id].quality, x.enchant, false, false, x.id end end
function GetTradeTargetItemLink(i) local x = theirs[i]; return x and link(x.id) end
function GetTradePlayerItemLink(i) local x = mine[i]; return x and link(x.id) end
function GetTargetTradeMoney() return theirMoney end
function GetPlayerTradeMoney() return myMoney end
iPressed, theyPressed = 0, 0  -- 1 while that side has Trade pressed
function openTrade(p)
  units.NPC = p
  theirs, mine, theirMoney, myMoney = {}, {}, 0, 0
  iPressed, theyPressed = 0, 0
  windowOpen = "trade"
  fire("TRADE_SHOW")
end
-- The game tells both sides who has Trade pressed.
function press(me, them) iPressed, theyPressed = me, them; fire("TRADE_ACCEPT_UPDATE", me, them) end
function iAccept() press(1, theyPressed) end
function theyAccept() press(iPressed, 1) end
-- A change in the window unpresses both.
local function changed() if iPressed == 1 or theyPressed == 1 then press(0, 0) end end
function theyAdd(slot, id, count, enchant) theirs[slot] = id and { id = id, count = count, enchant = enchant }; fire("TRADE_TARGET_ITEM_CHANGED", slot); changed() end
function iAdd(slot, id, count, enchant) mine[slot] = id and { id = id, count = count, enchant = enchant }; fire("TRADE_PLAYER_ITEM_CHANGED", slot); changed() end
function theyAddMoney(copper) theirMoney = copper; fire("TRADE_MONEY_CHANGED"); changed() end
function iAddMoney(copper) myMoney = copper; fire("PLAYER_TRADE_MONEY"); changed() end
-- The trade goes through. How the game reports the second press isn't
-- known for sure (Plunder 0.3.0 waited for "both pressed" and it never came
-- on Forever), so `how` is each way it might:
--   "mine"   you press, they press after you, and the game says no more (the default)
--   "theirs" they press, you press after them, and the game says no more
--   "both"   the game says both pressed before the items go
--   "reset"  it says both pressed, then that nobody has, then the items go
--   "late"   it says both pressed only after the items have gone
function completeTrade(how)
  how = how or "mine"
  if how == "theirs" then press(0, 1) else press(1, 0) end
  if how == "both" or how == "reset" then press(1, 1) end
  if how == "reset" then press(0, 0) end
  theirs, mine, theirMoney, myMoney = {}, {}, 0, 0
  fire("TRADE_TARGET_ITEM_CHANGED", 1)
  fire("TRADE_PLAYER_ITEM_CHANGED", 1)
  if how == "late" then press(1, 1) end
  units.NPC, windowOpen = nil, nil
  fire("TRADE_CLOSED")
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
end
function cancelTrade() units.NPC, windowOpen = nil, nil; fire("TRADE_CLOSED") end
Bob = { name = "Bob", guid = "Player-1-00000003" }

-- Frames.
local noop = function() end
local widgetMT = { __index = function() return noop end }
function widget(kind, name, parent, template)
  local w = setmetatable({ kind = kind, name = name, parent = parent, template = template, scripts = {},
                           shown = true, text = "", checked = false, enabled = true, alpha = 1, moving = false,
                           mouse = false }, widgetMT)
  function w:SetScript(s, fn) self.scripts[s] = fn end
  function w:GetScript(s) return self.scripts[s] end
  function w:RegisterEvent(e) events[e] = self end
  function w:SetText(t) self.text = t == nil and "" or tostring(t) end
  function w:GetText() return self.text end
  function w:SetTexture(t) self.texture = t end
  function w:SetColorTexture(r, g, b, a) self.colour = { r, g, b, a } end
  function w:SetChecked(v) self.checked = not not v end
  function w:GetChecked() return self.checked end
  function w:Show() self.shown = true; if self.scripts.OnShow then self.scripts.OnShow(self) end end
  function w:Hide() self.shown = false; if self.scripts.OnHide then self.scripts.OnHide(self) end end
  function w:SetShown(v) if v then self:Show() else self:Hide() end end
  function w:IsShown() return self.shown end
  function w:SetAlpha(a) self.alpha = a end
  function w:GetAlpha() return self.alpha end
  function w:CreateFontString(n) return widget("FontString", n, self) end
  function w:CreateTexture(n) return widget("Texture", n, self) end
  function w:SetEnabled(v) self.enabled = not not v end
  function w:IsEnabled() return self.enabled end
  function w:SetPoint(point, a, b, c, d)
    if type(a) == "number" then self.point = { point, nil, point, a, b } else self.point = { point, a, b, c, d } end
    if not rawget(self, "points") then self.points = {} end
    table.insert(self.points, self.point)
  end
  function w:ClearAllPoints() self.point, self.points = nil, nil end
  function w:GetPoint() local p = self.point or { "CENTER", nil, "CENTER", 0, 0 }; return p[1], p[2], p[3], p[4], p[5] end
  function w:EnableMouse(v) self.mouse = not not v end
  w.scale = 1
  function w:SetScale(v) assert(type(v) == "number" and v > 0, "a scale of " .. tostring(v)); self.scale = v end
  function w:GetScale() return self.scale end
  function w:SetSize(x, y) self.width, self.height = x, y end
  function w:GetHeight() return self.height end
  function w:SetHeight(y) self.height = y end
  function w:StartMoving() self.moving = true end
  function w:StopMovingOrSizing() self.moving = false end
  function w:Click(button)
    if not self.enabled or not self.shown then return end
    if self.kind == "CheckButton" then self.checked = not self.checked end
    if self.scripts.OnClick then self.scripts.OnClick(self, button or "LeftButton") end
  end
  -- The player drags the frame somewhere and lets go.
  function w:Drag(point, x, y)
    if self.scripts.OnDragStart then self.scripts.OnDragStart(self) end
    self.point = { point, nil, point, x, y }
    if self.scripts.OnDragStop then self.scripts.OnDragStop(self) end
  end
  if kind == "GameTooltip" then
    -- A tooltip the addon makes to read an item's lines.
    function w:SetBagItem(bag, slot)
      local it = bags[bag] and bags[bag][slot]
      self.tipLines = {}
      if it then
        self.tipLines[1] = it.name
        if it.locked then self.tipLines[2] = LOCKED end
      end
    end
    function w:NumLines() return #(self.tipLines or {}) end
    if name then
      for i = 1, 10 do
        _G[name .. "TextLeft" .. i] = { GetText = function() return w.tipLines and w.tipLines[i] end }
      end
    end
  end
  return w
end
function CreateFrame(kind, name, parent, template)
  local w = widget(kind, name, parent, template)
  if name then _G[name] = w end
  return w
end
UIParent = widget("Frame", "UIParent")
-- The game's loot window.
LootFrame = widget("Frame", "LootFrame")
LootFrame.shown = false
-- The game's tooltip. hover(id) puts an item in it and returns the lines an
-- addon added.
GameTooltip = widget("Frame", "GameTooltip")
GameTooltip.hooks, GameTooltip.added = {}, {}
function GameTooltip:HookScript(s, fn) self.hooks[s] = self.hooks[s] or {}; table.insert(self.hooks[s], fn) end
function GameTooltip:HasScript(s) return s == "OnTooltipSetItem" and tocVersion < 16000 end
function GameTooltip:GetItem() if self.item then return items[self.item].name, link(self.item) end end
function GameTooltip:AddLine(t) table.insert(self.added, t) end
function GameTooltip:SetText(t) self.added = { t } end
-- The minimap, and where the mouse is on screen.
Minimap = widget("Frame", "Minimap")
function Minimap:GetCenter() return 100, 100 end
function Minimap:GetWidth() return 140 end
function Minimap:GetEffectiveScale() return 1 end
cursorX, cursorY = 0, 0
function GetCursorPosition() return cursorX, cursorY end
-- Lines an addon adds to the game's tooltip come under a blank line and the
-- addon's name. This checks that, keeps the name's line in tipHeader (nil
-- when the addon added nothing) and takes the two lines out of `lines`, so
-- what is left reads as the addon's own lines. `first` is where the addon's
-- lines start. A header with no line under it fails too.
takenFrom = setmetatable({}, { __mode = "k" })
function takeHeader(lines, first)
  if takenFrom[lines] then return end
  tipHeader = nil
  if #lines < first then return end
  local all = {}
  for i, l in ipairs(lines) do all[i] = tostring(l) end
  if lines[first] ~= " " or #lines < first + 2 or plain(lines[first + 1]) ~= "Plunder" then
    error("the addon's lines don't come under a blank line and its name: " .. table.concat(all, " | "), 3)
  end
  takenFrom[lines] = true
  tipHeader = lines[first + 1]
  table.remove(lines, first)
  table.remove(lines, first)
end
postCalls = {}
function hover(id)
  GameTooltip.item, GameTooltip.added = id, {}
  if tocVersion >= 16000 then
    for _, fn in ipairs(postCalls) do fn(GameTooltip, { id = id, hyperlink = link(id) }) end
  else
    for _, fn in ipairs(GameTooltip.hooks.OnTooltipSetItem or {}) do fn(GameTooltip) end
  end
  takeHeader(GameTooltip.added, 1)
  return plain(table.concat(GameTooltip.added, "\n"))
end

-- The mouse goes over a macro on a bar that shows an item. Where tooltips
-- are added to through TooltipDataProcessor the macro's tooltip is a kind of
-- its own ("Macro"), so the calls for items don't run and the tooltip has no
-- item to give: what the macro shows is in the data's first line, as a kind
-- (0 an item, 1 a spell) and a number. Older clients ran OnTooltipSetItem.
-- `data` replaces what the game hands over, for the odd shapes; `tip` is
-- another tooltip than the game's main one.
macroCalls = {}
function hoverMacro(id, kind, data, tip)
  local kinds = Enum.TooltipDataType
  kind = kind or kinds.Item
  tip = tip or GameTooltip
  tip.item, tip.added = nil, {}
  if tocVersion >= 16000 then
    data = data or { type = kinds.Macro, lines = { { leftText = items[id] and items[id].name, tooltipType = kind, tooltipID = id } } }
    for _, fn in ipairs(macroCalls) do fn(tip, data) end
  elseif kind == kinds.Item then
    tip.item = id
    for _, fn in ipairs(GameTooltip.hooks.OnTooltipSetItem or {}) do fn(tip) end
  end
  takeHeader(tip.added, 1)
  return plain(table.concat(tip.added, "\n"))
end

-- World of Warcraft: Forever: a bag item's tooltip is read as data, tooltips
-- are added to through TooltipDataProcessor, names have surnames.
function forever()
  tocVersion = 16001
  units.player = { name = "Brann", second = "Quickfoot", guid = ME }
  C_TooltipInfo = {
    GetBagItem = function(bag, slot)
      local it = bags[bag] and bags[bag][slot]
      if not it then return end
      local lines = { { leftText = it.name } }
      if it.locked then lines[2] = { leftText = LOCKED } end
      return { lines = lines }
    end,
  }
  TooltipDataProcessor = { AddTooltipPostCall = function(kind, fn)
    must(kind == 0 or kind == 25, "asked for a kind of tooltip this game doesn't have: " .. tostring(kind))
    table.insert(kind == 0 and postCalls or macroCalls, fn)
  end }
end

-- The game's settings window.
categories, opened = {}, nil
Settings = {
  RegisterCanvasLayoutCategory = function(frame, name)
    local c = { frame = frame, name = name, id = 77 }
    function c:GetID() return self.id end
    table.insert(categories, c)
    return c
  end,
  RegisterCanvasLayoutSubcategory = function(parent, frame, name)
    local c = { frame = frame, name = name, id = 78, parent = parent }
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
function login(saved, char)
  PlunderDB, PlunderCharDB = saved, char
  events, timers, categories = {}, {}, {}
  assert(loadstring(ADDON_SRC, "Plunder.lua"))("Plunder")
  fire("ADDON_LOADED", "Plunder")
  fire("PLAYER_LOGIN")
  fire("PLAYER_ENTERING_WORLD", true, false)
end
-- Log in with automatic rolls switched on.
function rolling(char)
  char = char or {}
  char.rolls = true
  login(nil, char)
  grouped = true
end
function cmd(s) out = {}; SlashCmdList.PLUNDER(s); return plain(table.concat(out, "\n")) end
function printed() return plain(table.concat(out, "\n")) end
function ok(c, m) if not c then error("FAIL: " .. tostring(m), 2) end end
function list(t) return table.concat(t, " | ") end
function panel() return categories[1].frame end
function rollsPage() return categories[2].frame end
-- Text without colours and link codes: a link reads as [Its Name].
function plain(s) return (s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|H.-|h", ""):gsub("|h", "")) end
-- What the open menu offers, top to bottom.
function menu()
  local t = {}
  if not panel().menu:IsShown() then return t end
  for _, item in ipairs(panel().menu.items) do
    if item:IsShown() then t[#t + 1] = plain(item:GetText()) end
  end
  return t
end
function choose(label)
  for _, item in ipairs(panel().menu.items) do
    if item:IsShown() and plain(item:GetText()) == label then item:Click() return end
  end
  error("no '" .. label .. "' in the menu: " .. list(menu()), 2)
end
-- The toasts on screen, top to bottom.
function toasts()
  local t = {}
  for _, line in ipairs(PlunderToasts.lines) do
    if line:IsShown() then t[#t + 1] = plain(line.label:GetText()) end
  end
  return t
end
-- What is behind each toast on screen, top to bottom: "none", or how dark
-- the strip is ("50%") with its colour after it when that isn't black.
function backs()
  local t = {}
  for _, line in ipairs(PlunderToasts.lines) do
    if line:IsShown() then
      local back = line.back
      if type(back) ~= "table" or not back:IsShown() then
        t[#t + 1] = "none"
      else
        local c = rawget(back, "colour") or {}
        local black = c[1] == 0 and c[2] == 0 and c[3] == 0
        t[#t + 1] = tostring(c[4] and math.floor(c[4] * 100 + 0.5)) .. "%" .. (black and "" or " not black")
      end
    end
  end
  return t
end
-- The same, with each coin's picture written as (gold), (silver) or (copper),
-- and "icon:" in front of a line that has a picture at its left.
function coinToasts()
  local t = {}
  for _, line in ipairs(PlunderToasts.lines) do
    if line:IsShown() then
      local words = line.label:GetText():gsub("|TInterface\\MoneyFrame\\UI%-(%a+)Icon:0:0:2:0|t", function(coin) return "(" .. coin:lower() .. ")" end)
      t[#t + 1] = ((type(line.icon.texture) == "string" or type(line.icon.texture) == "number") and "icon:" or "") .. words
    end
  end
  return t
end
-- The minimap button's list, top to bottom: "[x] Fast loot".
function quick()
  local t = {}
  if not (PlunderQuickList and PlunderQuickList:IsShown()) then return t end
  for _, row in ipairs(PlunderQuickList.rows) do
    if row:IsShown() then t[#t + 1] = (row.check:IsShown() and "[x] " or "[ ] ") .. plain(row.label:GetText()) end
  end
  return t
end
-- Click the line of the list that starts with these words.
function flip(words)
  for _, row in ipairs(PlunderQuickList.rows) do
    if row:IsShown() and plain(row.label:GetText()):sub(1, #words) == words then row:Click() return end
  end
  error("no '" .. words .. "' in the list: " .. list(quick()), 2)
end
-- The mouse goes over the minimap button: what its tooltip says.
function tip()
  GameTooltip.added = {}
  PlunderMinimapButton.scripts.OnEnter(PlunderMinimapButton)
  return plain(table.concat(GameTooltip.added, "\n"))
end
-- A rule row on the rolls page, as words: "cloth armor -> Ask me".
function rule(i)
  local r = rollsPage().rows[i]
  if not r.frame:IsShown() then return nil end
  local value = r.value:IsShown() and (": " .. r.value:GetText()) or ""
  return r.when:GetText() .. value .. " -> " .. r.roll:GetText()
end
function rules() local t = {} for i = 1, #rollsPage().rows do t[#t + 1] = rule(i) end return t end
'''

SCENARIOS = {
# ---- settings ----
"first login sets up the defaults": r'''
  login(nil, nil)
  ok(PlunderDB.fast == true and PlunderDB.open == true, "fast loot and opening on")
  ok(PlunderDB.toasts == true and PlunderDB.toastMoney == true and PlunderDB.toastGroup == false, "toasts for your own loot")
  ok(PlunderDB.toastQuality == 0 and PlunderDB.trade == "whisper", "every quality; trades whispered")
  ok(PlunderCharDB.rolls == false, "automatic rolls start switched off")
  ok(PlunderCharDB.noRaid == true, "and never in raids")
  ok(#PlunderCharDB.rules == 7, "the starting rules: " .. #PlunderCharDB.rules)
''',
"saved settings are kept and missing ones filled in": r'''
  login({ fast = false, trade = "group", toastQuality = 2 }, { rolls = true, rules = { { when = "any", roll = "greed" } }, items = { [110] = "need" } })
  ok(PlunderDB.fast == false and PlunderDB.trade == "group" and PlunderDB.toastQuality == 2, "kept")
  ok(PlunderDB.open == true and PlunderDB.toasts == true, "filled in")
  ok(PlunderCharDB.rolls == true and #PlunderCharDB.rules == 1 and PlunderCharDB.items[110] == "need", "the character's rules are kept")
''',
"saved values that make no sense go back to the defaults": r'''
  login({ trade = "shout", toastQuality = "all", leave = "x" },
        { rules = { { when = "armor", value = 99, roll = "greed" }, { when = "any", roll = "dance" }, "junk", { when = "any", roll = "pass" } },
          items = { [110] = "dance", [107] = "pass" } })
  ok(PlunderDB.trade == "whisper" and PlunderDB.toastQuality == 0 and type(PlunderDB.leave) == "table", "account")
  ok(#PlunderCharDB.rules == 1 and PlunderCharDB.rules[1].roll == "pass", "broken rules are dropped: " .. #PlunderCharDB.rules)
  ok(PlunderCharDB.items[110] == nil and PlunderCharDB.items[107] == "pass", "and a broken item choice")
''',

# ---- fast loot ----
"fast loot takes everything at once and keeps the window out of sight": r'''
  login()
  corpse({ coins(), cloth() }, { hold = true })
  ok(list(looted) == "Linen Cloth | 12 Copper", list(looted))
  ok(LootFrame.alpha == 0, "the window is in sight")
  closeLoot()
  ok(LootFrame.alpha == 1, "the window is back for next time")
''',
"holding the auto loot key shows the window and takes nothing": r'''
  login()
  shift = true
  corpse({ coins(), cloth() }, { hold = true })
  ok(#asked == 0 and LootFrame.alpha == 1, list(asked))
''',
"with the game's Auto Loot off, fast loot only runs while the key is held": r'''
  login()
  cvars.autoLootDefault = "0"
  corpse({ coins() }, { hold = true })
  ok(#asked == 0 and LootFrame.alpha == 1, "took loot without being asked: " .. list(asked))
  closeLoot()
  shift = true
  corpse({ coins() })
  ok(list(looted) == "12 Copper", list(looted))
''',
"fast loot switched off: nothing is taken": r'''
  login({ fast = false })
  corpse({ coins(), cloth() }, { hold = true })
  ok(#asked == 0 and LootFrame.alpha == 1, list(asked))
''',
"a slot that isn't yours to take is left, and the window stays in sight": r'''
  login()
  corpse({ coins(), { kind = 1, name = "Silk Mantle", quality = 2, locked = true } }, { hold = true })
  ok(list(looted) == "12 Copper", list(looted))
  ok(LootFrame.alpha == 1, "the window is hidden with loot left in it")
''',
"an item that asks before binding brings the window back": r'''
  login()
  corpse({ { kind = 1, name = "Deepfathom Girdle", quality = 3, bop = true }, cloth() }, { hold = true })
  ok(list(looted) == "Linen Cloth", list(looted))
  ok(LootFrame.alpha == 1, "the window is hidden behind the question")
''',
"full bags bring the window back": r'''
  login()
  corpse({ { kind = 1, name = "Linen Cloth", full = true } }, { hold = true })
  ok(LootFrame.alpha == 1, "the window is hidden with loot left in it")
''',
"loot the game doesn't hand over shows up after a moment": r'''
  login()
  corpse({ { kind = 1, name = "Linen Cloth", stays = true } }, { hold = true })
  ok(LootFrame.alpha == 0, "hidden at first")
  advance(1)
  ok(LootFrame.alpha == 1, "still hidden with loot left in it")
''',
"as master looter, items to hand out are left in the window": r'''
  login()
  grouped, lootMethod, threshold = true, 2, 2
  corpse({ coins(), cloth(), { kind = 1, name = "Silk Mantle", quality = 2 }, { kind = 1, name = "Stonecutter Axe", quality = 3 } }, { hold = true })
  ok(list(looted) == "Linen Cloth | 12 Copper", list(looted))
  ok(LootFrame.alpha == 1, "the window is hidden with items to hand out")
''',
"master loot only counts in a group": r'''
  login()
  grouped, lootMethod, threshold = false, 2, 2
  corpse({ { kind = 1, name = "Silk Mantle", quality = 2 } })
  ok(list(looted) == "Silk Mantle", list(looted))
''',
"empty slots are skipped, and a second ready signal takes nothing twice": r'''
  login()
  loot, lootOpen = { coins(), { kind = 0, name = "gone" }, cloth() }, true
  fire("LOOT_READY", true)
  fire("LOOT_READY", true)
  ok(list(asked) == "Linen Cloth | 12 Copper", list(asked))
''',
"the window comes back by itself if the loot never closes": r'''
  login()
  corpse({ coins() }, { hold = true })
  advance(10)
  ok(LootFrame.alpha == 1, "left invisible")
''',

# ---- opening ----
"a clam in your bags is opened and its loot taken": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true })
  fire("BAG_UPDATE_DELAYED")
  ok(#used == 0, "waits a moment first")
  advance(2)
  ok(list(used) == "Big-mouth Clam", list(used))
  ok(list(looted) == "Small Pearl", list(looted))
''',
"what Plunder opens is looted even with the game's Auto Loot off": r'''
  login()
  cvars.autoLootDefault = "0"
  put(0, 3, { id = 200, hasLoot = true })
  fire("BAG_UPDATE_DELAYED")
  advance(2)
  ok(list(looted) == "Small Pearl", list(looted))
  -- and a corpse you open afterwards is still yours to look through
  corpse({ coins() }, { hold = true })
  ok(list(looted) == "Small Pearl", "took loot from a corpse: " .. list(looted))
''',
"a locked lockbox is left alone, an unlocked one is opened": r'''
  login()
  put(0, 1, { id = 201, hasLoot = true, locked = true })
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, list(used))
  bags[0][1].locked = false
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(list(used) == "Iron Lockbox", list(used))
''',
"Forever: a locked lockbox is left alone, an unlocked one is opened": r'''
  forever()
  login()
  put(0, 1, { id = 201, hasLoot = true, locked = true })
  put(1, 4, { id = 202, hasLoot = true })
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(list(used) == "Heavy Crate", list(used))
''',
"nothing is opened in a fight; it opens when the fight ends": r'''
  login()
  fighting = true
  put(0, 3, { id = 200, hasLoot = true })
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, list(used))
  fighting = false
  fire("PLAYER_REGEN_ENABLED")
  advance(2)
  ok(list(used) == "Big-mouth Clam", list(used))
''',
"nothing is opened at a vendor, bank, mailbox or auction house": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true })
  for _, w in ipairs({ "vendor", "bank", "mail", "auction" }) do
    openWindow(w)
    fire("BAG_UPDATE_DELAYED")
    advance(5)
    ok(#used == 0, w .. ": " .. list(used))
    closeWindow(w)
    if w ~= "auction" then openWindow("auction") advance(5) closeWindow("auction") end
    ok(#used == 0, "opened in the gap")
  end
  advance(2)
  ok(list(used) == "Big-mouth Clam", "opens once they are all closed: " .. list(used))
''',
"a mail window that was never closed in the game's eyes doesn't keep containers shut": r'''
  login()
  cmd("debug")
  fire("MAIL_SHOW")  -- and no MAIL_CLOSED ever comes: seen on Forever
  put(0, 3, { id = 200, hasLoot = true })
  out = {}
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(list(used) == "Big-mouth Clam", "the game says no mailbox is open: " .. list(used))
  ok(printed():find("the mail window was marked open, but the game says it is closed", 1, true), printed())
  put(0, 3, { id = 200, hasLoot = true })
  out = {}
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 2 and not printed():find("marked open", 1, true), "forgotten, so it isn't said again: " .. printed())
''',
"a window the game says is open keeps containers shut, even when no event said so": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true })
  for _, w in ipairs({ "vendor", "bank", "mail", "auction" }) do
    windowOpen = w
    fire("BAG_UPDATE_DELAYED")
    advance(5)
    ok(#used == 0, w .. ": " .. list(used))
  end
  windowOpen = nil
  fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", Enum.PlayerInteractionType.Auctioneer)
  advance(2)
  ok(list(used) == "Big-mouth Clam", "it looks again when the game says a window closed: " .. list(used))
''',
"the guild bank counts as the bank": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true })
  KINDS.bank = "GuildBanker"
  windowOpen = "bank"
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, list(used))
''',
"a window that is on screen keeps containers shut, whatever the game answers": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true })
  for _, name in ipairs({ "MerchantFrame", "BankFrame", "MailFrame", "AuctionHouseFrame", "AuctionFrame", "TradeFrame" }) do
    local shown = true
    _G[name] = { IsShown = function() return shown end }
    fire("BAG_UPDATE_DELAYED")
    advance(5)
    ok(#used == 0, name .. ": " .. list(used))
    shown = false
  end
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(list(used) == "Big-mouth Clam", list(used))
''',
"a game that can't be asked is believed by its events": r'''
  C_PlayerInteractionManager = nil
  login()
  put(0, 3, { id = 200, hasLoot = true })
  fire("MAIL_SHOW")
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, list(used))
  fire("MAIL_CLOSED")
  advance(2)
  ok(list(used) == "Big-mouth Clam", list(used))
''',
"an answer the game hides, or a failing question, leaves the events believed": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true })
  fire("MAIL_SHOW")
  C_PlayerInteractionManager.IsInteractingWithNpcOfType = function() return SECRET end
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, "hidden: " .. list(used))
  C_PlayerInteractionManager.IsInteractingWithNpcOfType = function() error("not now") end
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, "failing: " .. list(used))
  Enum.PlayerInteractionType = nil
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, "no kinds to ask about: " .. list(used))
''',
"debug says which window is in the way, and how Plunder knows": r'''
  login()
  ok(cmd("debug"):find("No window that stops containers opening is up.", 1, true), printed())
  cmd("debug")
  windowOpen = "mail"
  ok(cmd("debug"):find("In the way of opening containers: the mail window (the game says so).", 1, true), printed())
  cmd("debug")
  windowOpen = nil
  MailFrame = { IsShown = function() return true end }
  ok(cmd("debug"):find("In the way of opening containers: the mail window (it is on screen).", 1, true), printed())
  cmd("debug")
  MailFrame = nil
  openTrade(Bob)
  ok(cmd("debug"):find("In the way of opening containers: the trade window (an event said so).", 1, true), printed())
''',
"nothing is opened during a trade": r'''
  login({ trade = "off" })
  put(0, 3, { id = 200, hasLoot = true })
  openTrade(Bob)
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, list(used))
  cancelTrade()
  advance(2)
  ok(list(used) == "Big-mouth Clam", list(used))
''',
"nothing is opened while you cast, channel, or are dead": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true })
  casting = "Hearthstone"
  fire("BAG_UPDATE_DELAYED")
  advance(1)
  ok(#used == 0, "while casting")
  casting, channeling = nil, "Fishing"
  advance(3)
  ok(#used == 0, "while channeling")
  channeling, dead = nil, true
  advance(3)
  ok(#used == 0, "while dead")
  dead = false
  advance(3)
  ok(list(used) == "Big-mouth Clam", "keeps looking until it can: " .. list(used))
''',
"containers are opened one at a time": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true, hold = true })
  put(0, 4, { id = 202, hasLoot = true })
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(list(used) == "Big-mouth Clam", "opened the second while looting the first: " .. list(used))
  closeLoot()
  advance(2)
  ok(list(used) == "Big-mouth Clam | Heavy Crate", list(used))
''',
"a container that won't open is tried twice and then left": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true, stuck = true })
  fire("BAG_UPDATE_DELAYED")
  advance(60)
  fire("BAG_UPDATE_DELAYED")
  advance(60)
  ok(#used == 2, "tries: " .. #used)
''',
"clam after clam landing in the same bag slot is opened, however many": r'''
  login()
  for i = 1, 5 do
    put(0, 3, { id = 200, hasLoot = true })
    fire("BAG_UPDATE_DELAYED")
    advance(5)
    ok(#used == i and bags[0][3] == nil, "clam " .. i .. " in that slot wasn't opened: " .. #used)
  end
''',
"a stack of clams is opened down to the last one": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true, count = 5 })
  fire("BAG_UPDATE_DELAYED")
  advance(60)
  ok(#used == 5 and bags[0][3] == nil, "opened " .. #used .. " of 5")
''',
"a container that was left alone is forgotten once it has gone from its slot": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true, stuck = true })
  fire("BAG_UPDATE_DELAYED")
  advance(60)
  ok(#used == 2, "tries: " .. #used)
  put(0, 3, { id = 2589 })  -- you moved it, and something else is there now
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  put(0, 3, { id = 200, hasLoot = true })
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 3 and bags[0][3] == nil, "a new one in that slot is opened: " .. #used)
''',
"a new clam is opened even when it lands at once where a stubborn one was": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true, stuck = true })
  fire("BAG_UPDATE_DELAYED")
  advance(60)
  ok(#used == 2, "tries: " .. #used)
  bags[0][3] = nil
  fire("BAG_UPDATE_DELAYED")
  put(0, 3, { id = 200, hasLoot = true })  -- before Plunder has looked again
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 3 and bags[0][3] == nil, "opened: " .. #used)
''',
"a stubborn container in a stack is still left after two tries": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true, stuck = true, count = 4 })
  put(0, 4, { id = 2589 })
  fire("BAG_UPDATE_DELAYED")
  advance(60)
  bags[0][4] = nil  -- something else in your bags changes
  fire("BAG_UPDATE_DELAYED")
  advance(60)
  ok(#used == 2, "tries: " .. #used)
''',
"while the game hides your bags, a stubborn container isn't forgotten": r'''
  login()
  put(0, 3, { id = 200, hasLoot = true, stuck = true })
  fire("BAG_UPDATE_DELAYED")
  advance(60)
  ok(#used == 2, "tries: " .. #used)
  for _, how in ipairs({ "all", "fields" }) do
    secretBags = how
    fire("BAG_UPDATE_DELAYED")
    advance(5)
    secretBags = false
    fire("BAG_UPDATE_DELAYED")
    advance(60)
    ok(#used == 2, "hidden (" .. how .. "), then tried again: " .. #used)
  end
''',
"debug says when a container is left alone, once": r'''
  login()
  cmd("debug")
  put(0, 3, { id = 200, hasLoot = true, stuck = true })
  fire("BAG_UPDATE_DELAYED")
  advance(60)
  ok(printed():find("leaving Big-mouth Clam alone: it was used 2 times and is still there", 1, true), printed())
  out = {}
  fire("BAG_UPDATE_DELAYED")
  advance(60)
  ok(printed() == "", "said once: " .. printed())
''',
"things that aren't containers are never used": r'''
  login()
  put(0, 1, { id = 2589 })
  put(0, 2, { id = 107 })
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, list(used))
''',
"opening switched off: nothing is opened": r'''
  login({ open = false })
  put(0, 3, { id = 200, hasLoot = true })
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, list(used))
''',
"/plunder leave keeps a container closed, and again lets it open": r'''
  login()
  local o = cmd("leave " .. link(200))
  ok(o:find("%[Big%-mouth Clam%]") and o:find("closed"), o)
  ok(PlunderDB.leave[200] == "Big-mouth Clam", "saved")
  put(0, 3, { id = 200, hasLoot = true })
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, list(used))
  ok(cmd("leave"):find("Big%-mouth Clam"), cmd("leave"))
  o = cmd("leave " .. link(200))
  ok(o:find("open"), o)
  advance(5)
  ok(list(used) == "Big-mouth Clam", list(used))
''',
"/plunder leave without an item says how to use it": r'''
  login()
  local o = cmd("leave")
  ok(o:find("shift") or o:find("Shift"), o)
''',

# ---- toasts ----
"an item you loot shows as a toast, then goes away": r'''
  login()
  getLoot(101)
  ok(list(toasts()) == "[Silk Mantle]", list(toasts()))
  advance(30)
  ok(#toasts() == 0, list(toasts()))
''',
"a stack shows how many": r'''
  login()
  getLoot(2589, 3)
  ok(list(toasts()) == "[Linen Cloth] x3", list(toasts()))
''',
"the newest toast is at the bottom, and only so many fit": r'''
  login()
  for _, id in ipairs({ 101, 102, 103, 104, 105, 106, 107, 108 }) do getLoot(id) end
  local t = toasts()
  ok(#t == 6, "lines: " .. #t)
  ok(t[1] == "[Warden's Cloak]" and t[6] == "[Whistle of the Ram]", list(t))
''',
"toasts leave in the order they came": r'''
  login()
  getLoot(101)
  advance(3)
  getLoot(102)
  advance(3)
  ok(list(toasts()) == "[Rough Hide Belt]", list(toasts()))
''',
"toasts can be kept to better loot": r'''
  login({ toastQuality = 2 })
  getLoot(2589)
  getLoot(112)
  getLoot(101)
  ok(list(toasts()) == "[Silk Mantle]", list(toasts()))
''',
"coins you loot show as a toast, unless that is switched off": r'''
  login()
  fire("CHAT_MSG_MONEY", "You loot 3 Silver, 20 Copper")
  fire("CHAT_MSG_MONEY", "Your share of the loot is 1 Silver, 5 Copper.")
  ok(list(coinToasts()) == "3(silver) 20(copper) | 1(silver) 5(copper)", "one line, each coin with its own picture: " .. list(coinToasts()))
  ok(PlunderToasts.lines[1].label:GetText() == "3|TInterface\\MoneyFrame\\UI-SilverIcon:0:0:2:0|t 20|TInterface\\MoneyFrame\\UI-CopperIcon:0:0:2:0|t", PlunderToasts.lines[1].label:GetText())
  login({ toastMoney = false })
  fire("CHAT_MSG_MONEY", "You loot 3 Silver, 20 Copper")
  ok(#toasts() == 0, list(toasts()))
''',
"a coin toast leaves out the coins you got none of": r'''
  login()
  fire("CHAT_MSG_MONEY", "You loot 2 Gold, 5 Copper")
  fire("CHAT_MSG_MONEY", "You loot 1 Gold, 14 Silver, 7 Copper")
  fire("CHAT_MSG_MONEY", "You loot 40 Copper")
  fire("CHAT_MSG_MONEY", "You loot 1,250 Gold, 3 Silver")
  ok(list(coinToasts()) == "2(gold) 5(copper) | 1(gold) 14(silver) 7(copper) | 40(copper) | 1250(gold) 3(silver)", list(coinToasts()))
''',
"a coin toast after an item toast has no picture left over at its side": r'''
  login()
  getLoot(101)
  fire("CHAT_MSG_MONEY", "You loot 3 Silver")
  local t = coinToasts()
  ok(t[1]:find("^icon:") and t[2] == "3(silver)", "the item keeps its picture, the coins have theirs in the line: " .. list(t))
  advance(6)
  fire("CHAT_MSG_MONEY", "You loot 4 Silver")
  ok(list(coinToasts()) == "4(silver)", "and the first line doesn't keep the item's: " .. list(coinToasts()))
''',
"coins are read in the game's own language": r'''
  YOU_LOOT_MONEY, LOOT_MONEY_SPLIT = "Vous ramassez %s", "Votre part du butin : %s."
  GOLD_AMOUNT, SILVER_AMOUNT, COPPER_AMOUNT = "%d Or", "%d Argent", "%d Cuivre (pc.)"
  login()
  fire("CHAT_MSG_MONEY", "Vous ramassez 1 Or, 3 Argent, 20 Cuivre (pc.)")
  fire("CHAT_MSG_MONEY", "Votre part du butin : 2 Argent.")
  ok(list(coinToasts()) == "1(gold) 3(silver) 20(copper) | 2(silver)", list(coinToasts()))
''',
"coins the addon can't count show as the game wrote them, with a coin beside them": r'''
  login()
  fire("CHAT_MSG_MONEY", "You loot a handful of buttons")
  ok(list(coinToasts()) == "icon:a handful of buttons", list(coinToasts()))
  GOLD_AMOUNT, SILVER_AMOUNT, COPPER_AMOUNT = nil, nil, 7
  login()
  fire("CHAT_MSG_MONEY", "You loot 3 Silver, 20 Copper")
  ok(list(coinToasts()) == "icon:3 Silver, 20 Copper", "a game without the coin words: " .. list(coinToasts()))
''',
"your group's loot shows only if you ask for it, with who got it": r'''
  login()
  theyLoot("Ann", 105)
  ok(#toasts() == 0, list(toasts()))
  login({ toastGroup = true })
  theyLoot("Ann", 105)
  theyLoot("Cid", 2589, 2)
  ok(list(toasts()) == "[Stonecutter Axe]  Ann | [Linen Cloth] x2  Cid", list(toasts()))
''',
"toasts switched off: nothing shows": r'''
  login({ toasts = false })
  getLoot(101)
  fire("CHAT_MSG_MONEY", "You loot 3 Silver, 20 Copper")
  ok(#toasts() == 0, list(toasts()))
''',
"things you make, and lines that can't be read, are not toasts": r'''
  forever()
  login({ toastGroup = true })
  fire("CHAT_MSG_LOOT", format(LOOT_ITEM_CREATED_SELF, link(2589)), "", "", "", "Brann")
  fire("CHAT_MSG_LOOT", "Ann rolls Need on something", "", "", "", "Ann")
  fire("CHAT_MSG_LOOT", SECRET, "", "", "", SECRET)
  fire("CHAT_MSG_MONEY", SECRET)
  ok(#toasts() == 0, list(toasts()))
''',
"/plunder test shows sample toasts": r'''
  login()
  local o = cmd("test")
  ok(#toasts() >= 2, list(toasts()))
  ok(coinToasts()[2] == "12(silver) 40(copper)", "the coin sample looks like the real thing: " .. list(coinToasts()))
  ok(o:find("toast"), o)
''',
"the toasts can be moved, and stay where you put them": r'''
  login()
  panel():Show()
  ok(PlunderToasts.handle:IsShown() == false, "the handle is hidden to start with")
  panel().move:Click()
  ok(PlunderToasts.handle:IsShown(), "the handle shows")
  PlunderToasts:Drag("TOPLEFT", 40, -300)
  ok(PlunderDB.toastAt[1] == "TOPLEFT" and PlunderDB.toastAt[2] == 40 and PlunderDB.toastAt[3] == -300, "saved")
  panel().move:Click()
  ok(PlunderToasts.handle:IsShown() == false, "and hides again")
  local saved = PlunderDB
  login(saved)
  local point, _, _, x, y = PlunderToasts:GetPoint()
  ok(point == "TOPLEFT" and x == 40 and y == -300, tostring(point) .. " " .. tostring(x) .. " " .. tostring(y))
''',
"the Size dropdown makes the toasts bigger and smaller, and shows two samples": r'''
  login()
  ok(PlunderDB.toastSize == 100 and PlunderToasts.scale == 1, "100% to start with: " .. tostring(PlunderToasts.scale))
  panel():Show()
  ok(panel().toastSize:GetText() == "100%", panel().toastSize:GetText())
  getLoot(2589)
  panel().toastSize:Click()
  ok(list(menu()) == "75% | 100% | 125% | 150% | 175% | 200%", list(menu()))
  choose("150%")
  ok(PlunderDB.toastSize == 150 and PlunderToasts.scale == 1.5, tostring(PlunderDB.toastSize) .. " " .. tostring(PlunderToasts.scale))
  ok(panel().toastSize:GetText() == "150%", panel().toastSize:GetText())
  ok(#toasts() == 2 and toasts()[1] == "[A sample of loot] x2" and coinToasts()[2] == "12(silver) 40(copper)",
    "two samples, in place of what was there: " .. list(coinToasts()))
  panel().toastSize:Click()
  choose("75%")
  ok(PlunderToasts.scale == 0.75 and #toasts() == 2, "the samples don't pile up: " .. list(toasts()))
  local saved = PlunderDB
  login(saved)
  ok(PlunderToasts.scale == 0.75, "kept over a /reload: " .. tostring(PlunderToasts.scale))
  panel():Show()
  ok(panel().toastSize:GetText() == "75%", panel().toastSize:GetText())
''',
"toasts have nothing behind them until a background is picked": r'''
  login()
  ok(PlunderDB.toastBack == 0, "none to start with: " .. tostring(PlunderDB.toastBack))
  getLoot(2589); getLoot(2589)
  ok(#toasts() == 2 and list(backs()) == "none | none", list(backs()))
  panel():Show()
  ok(panel().toastBack:GetText() == "None", panel().toastBack:GetText())
''',
"the Background dropdown puts a dark strip behind each toast, and shows two samples": r'''
  login()
  panel():Show()
  getLoot(2589)
  -- The choice in the menu that is coloured: the one in use now.
  local function current()
    for _, item in ipairs(panel().menu.items) do
      if item:IsShown() and item:GetText() ~= plain(item:GetText()) then return plain(item:GetText()) end
    end
  end
  panel().toastBack:Click()
  ok(current() == "None", "the menu marks the one in use: " .. tostring(current()))
  ok(list(menu()) == "None | 5% | 10% | 15% | 20% | 25% | 30% | 35% | 40% | 45% | 50% | 55% | 60% | 65% | 70% | 75% | 80% | 85% | 90% | 95% | 100%", list(menu()))
  choose("50%")
  ok(PlunderDB.toastBack == 50 and panel().toastBack:GetText() == "50%", tostring(PlunderDB.toastBack) .. " " .. panel().toastBack:GetText())
  ok(#toasts() == 2 and toasts()[1] == "[A sample of loot] x2", "two samples, in place of what was there: " .. list(toasts()))
  ok(list(backs()) == "50% | 50%", "a black strip at half strength behind each: " .. list(backs()))
  panel().toastBack:Click()
  ok(current() == "50%", "and marks the new one after a pick: " .. tostring(current()))
  choose("5%")
  ok(list(backs()) == "5% | 5%" and #toasts() == 2, "the samples don't pile up: " .. list(backs()))
  panel().toastBack:Click()
  choose("100%")
  ok(list(backs()) == "100% | 100%" and panel().toastBack:GetText() == "100%", list(backs()))
  panel().toastBack:Click()
  ok(list(menu()):find("None | 5%", 1, true), "the menu opens again: " .. list(menu()))
  choose("None")
  ok(PlunderDB.toastBack == 0 and list(backs()) == "none | none" and panel().toastBack:GetText() == "None", list(backs()))
''',
"the background is kept over a /reload and is behind real loot too": r'''
  login({ toastBack = 35 })
  ok(PlunderDB.toastBack == 35, tostring(PlunderDB.toastBack))
  getLoot(2589)
  fire("CHAT_MSG_MONEY", "You loot 3 Silver, 20 Copper")
  ok(#toasts() == 2 and list(backs()) == "35% | 35%", list(toasts()) .. " / " .. list(backs()))
  panel():Show()
  ok(panel().toastBack:GetText() == "35%", panel().toastBack:GetText())
''',
"a toast's strip is as wide as its picture and words, and a little lower than its line": r'''
  login({ toastBack = 50 })
  for i, line in ipairs(PlunderToasts.lines) do
    local back = line.back
    ok(type(back) == "table" and back.kind == "Texture" and back.parent == line, "line " .. i .. " has a strip of its own")
    local left, right
    local points = rawget(back, "points") or {}
    for _, p in ipairs(points) do
      if p[1] == "LEFT" and p[2] == line then left = p end
      if p[1] == "RIGHT" and p[2] == line.label and p[3] == "RIGHT" then right = p end
    end
    ok(left and left[4] <= 0, "line " .. i .. ": it starts at the line's left edge")
    ok(right and right[4] > 0, "line " .. i .. ": it ends a little past the words")
    ok(#points == 2, "line " .. i .. ": and is held by nothing else")
    ok(rawget(back, "height") == 18, "line " .. i .. ": lines are 20 high, so strips don't touch: " .. tostring(rawget(back, "height")))
    ok(back:IsShown() == false, "line " .. i .. ": hidden until a toast is on it")
  end
''',
"a saved background that isn't on the list goes back to none": r'''
  for _, bad in ipairs({ 37, -5, 105, 2.5, "dark", true }) do
    login({ toastBack = bad })
    ok(PlunderDB.toastBack == 0, tostring(bad) .. " -> " .. tostring(PlunderDB.toastBack))
    getLoot(2589)
    ok(list(backs()) == "none", tostring(bad) .. " -> " .. list(backs()))
  end
  for _, good in ipairs({ 0, 5, 50, 95, 100 }) do
    login({ toastBack = good })
    ok(PlunderDB.toastBack == good, "kept: " .. tostring(good) .. " -> " .. tostring(PlunderDB.toastBack))
  end
''',
"Lines at once sets how many toasts show": r'''
  login()
  ok(PlunderDB.toastLines == 6 and PlunderToasts.height == 120, "six to start with: " .. tostring(PlunderToasts.height))
  for i = 2, 9 do getLoot(2589, i) end
  ok(list(toasts()) == "[Linen Cloth] x4 | [Linen Cloth] x5 | [Linen Cloth] x6 | [Linen Cloth] x7 | [Linen Cloth] x8 | [Linen Cloth] x9", list(toasts()))
  panel():Show()
  ok(panel().toastLines:GetText() == "6", panel().toastLines:GetText())
  panel().toastLines:Click()
  ok(list(menu()) == "3 | 4 | 5 | 6 | 7 | 8 | 9 | 10", list(menu()))
  choose("3")
  ok(PlunderDB.toastLines == 3 and PlunderToasts.height == 60 and panel().toastLines:GetText() == "3", tostring(PlunderToasts.height))
  ok(#toasts() == 2, "the samples: " .. list(toasts()))
  for i = 2, 9 do getLoot(2589, i) end
  ok(list(toasts()) == "[Linen Cloth] x7 | [Linen Cloth] x8 | [Linen Cloth] x9", "the newest three: " .. list(toasts()))
  panel().toastLines:Click()
  choose("10")
  for i = 2, 13 do getLoot(2589, i) end
  ok(#toasts() == 10 and toasts()[10] == "[Linen Cloth] x13" and PlunderToasts.height == 200, list(toasts()))
  local saved = PlunderDB
  login(saved)
  ok(PlunderToasts.height == 200, "kept over a /reload")
  for i = 2, 13 do getLoot(2589, i) end
  ok(#toasts() == 10, list(toasts()))
''',
"a size or a number of lines that isn't one of the choices goes back to the usual": r'''
  login({ toastSize = 37, toastLines = 99 })
  ok(PlunderDB.toastSize == 100 and PlunderDB.toastLines == 6 and PlunderToasts.scale == 1, tostring(PlunderDB.toastSize) .. " " .. tostring(PlunderDB.toastLines))
  login({ toastSize = "big", toastLines = 4.5 })
  ok(PlunderDB.toastSize == 100 and PlunderDB.toastLines == 6, tostring(PlunderDB.toastSize) .. " " .. tostring(PlunderDB.toastLines))
  login({ toastSize = 200, toastLines = 3 })
  ok(PlunderDB.toastSize == 200 and PlunderDB.toastLines == 3 and PlunderToasts.scale == 2 and PlunderToasts.height == 60, "the ends of both lists are kept")
  login({ toastSize = 75, toastLines = 10 })
  ok(PlunderDB.toastSize == 75 and PlunderDB.toastLines == 10, "and the other ends")
  login({ toastLines = 2 })
  ok(PlunderDB.toastLines == 6, "two is too few")
''',
"the toasts stay where they are on the screen when their size changes": r'''
  login()
  local point, _, _, x, y = PlunderToasts:GetPoint()
  ok(point == "CENTER" and x == 320 and y == -80, "where they start")
  panel():Show()
  panel().toastSize:Click()
  choose("200%")
  point, _, _, x, y = PlunderToasts:GetPoint()
  ok(point == "CENTER" and x == 160 and y == -40, "at twice the size the same place is half as far in the toasts' own measure: " .. x .. " " .. y)
  panel().move:Click()
  PlunderToasts:Drag("TOPLEFT", 30, -100)
  ok(PlunderDB.toastAt[2] == 60 and PlunderDB.toastAt[3] == -200, "saved in the screen's measure: " .. PlunderDB.toastAt[2] .. " " .. PlunderDB.toastAt[3])
  panel().toastSize:Click()
  choose("100%")
  point, _, _, x, y = PlunderToasts:GetPoint()
  ok(point == "TOPLEFT" and x == 60 and y == -200, x .. " " .. y)
  ok(PlunderDB.toastAt[2] == 60 and PlunderDB.toastAt[3] == -200, "and what is saved doesn't move")
  local saved = PlunderDB
  saved.toastSize = 125
  login(saved)
  point, _, _, x, y = PlunderToasts:GetPoint()
  ok(point == "TOPLEFT" and x == 48 and y == -160, x .. " " .. y)
''',

# ---- moving the toasts ----
"closing the settings ends moving the toasts": r'''
  login()
  panel():Show()
  panel().move:Click()
  ok(PlunderToasts.handle:IsShown() and PlunderToasts.mouse == true, "the drag box shows")
  ok(panel().move:GetText() == "Done moving", panel().move:GetText())
  panel():Hide()
  ok(PlunderToasts.handle:IsShown() == false, "the drag box stayed after the settings closed")
  ok(PlunderToasts.mouse == false, "the toasts still catch the mouse")
  panel():Show()
  ok(panel().move:GetText() == "Move the toasts", panel().move:GetText())
  -- closing the page when nothing is being moved doesn't bring the box up
  panel():Hide()
  ok(PlunderToasts.handle:IsShown() == false and PlunderToasts.mouse == false, "closing the settings showed the drag box")
''',
"/plunder move shows the drag box without the settings, and a right-click on it finishes": r'''
  login()
  local o = cmd("move")
  ok(PlunderToasts.handle:IsShown() and PlunderToasts.mouse == true, "the drag box shows")
  ok(o:find("[Rr]ight%-click") and o:find("/plunder move", 1, true), o)
  ok(PlunderToasts.handle.words:GetText():find("[Rr]ight%-click"), "the box says how to finish: " .. PlunderToasts.handle.words:GetText())
  PlunderToasts:Drag("TOPLEFT", 40, -300)
  ok(PlunderDB.toastAt[1] == "TOPLEFT" and PlunderDB.toastAt[2] == 40 and PlunderDB.toastAt[3] == -300, "saved")
  PlunderToasts.scripts.OnMouseUp(PlunderToasts, "LeftButton")
  ok(PlunderToasts.handle:IsShown(), "a left click doesn't finish")
  PlunderToasts.scripts.OnMouseUp(PlunderToasts, "RightButton")
  ok(PlunderToasts.handle:IsShown() == false and PlunderToasts.mouse == false, "a right-click finishes")
  cmd("move")
  ok(PlunderToasts.handle:IsShown(), "shown again")
  o = cmd("move")
  ok(PlunderToasts.handle:IsShown() == false and o:find("stay"), "and /plunder move again finishes: " .. o)
''',
"the settings page's button follows /plunder move": r'''
  login()
  panel():Show()
  cmd("move")
  ok(panel().move:GetText() == "Done moving", panel().move:GetText())
  PlunderToasts.scripts.OnMouseUp(PlunderToasts, "RightButton")
  ok(panel().move:GetText() == "Move the toasts", panel().move:GetText())
''',

# ---- the minimap button ----
"a button sits on the minimap's edge": r'''
  login()
  local b = PlunderMinimapButton
  ok(b and b:IsShown() and b.parent == Minimap, "no button on the minimap")
  local x, y = b.point[4], b.point[5]
  ok(b.point[2] == Minimap and math.abs(math.sqrt(x * x + y * y) - 75) < 1, "on the edge: " .. tostring(x) .. ", " .. tostring(y))
  ok(PlunderQuickList:IsShown() == false, "the list is closed to start with")
''',
"a left-click opens one list of ticks, and another closes it": r'''
  login()
  PlunderMinimapButton:Click()
  ok(list(quick()) == "[x] Fast loot | [x] Open clams and crates | [x] Loot toasts on screen | [ ] Automatic rolls | [x] Trade summary: whisper the other player", list(quick()))
  PlunderMinimapButton:Click()
  ok(PlunderQuickList:IsShown() == false, "still open")
''',
"the list shows what is saved": r'''
  login({ fast = false, toasts = false, trade = "off" }, { rolls = true })
  PlunderMinimapButton:Click()
  ok(list(quick()) == "[ ] Fast loot | [x] Open clams and crates | [ ] Loot toasts on screen | [x] Automatic rolls | [ ] Trade summary", list(quick()))
''',
"clicking Fast loot in the list switches it, and the list stays open": r'''
  login()
  PlunderMinimapButton:Click()
  flip("Fast loot")
  ok(PlunderDB.fast == false, "saved")
  ok(quick()[1] == "[ ] Fast loot", "the list stays open and shows it: " .. list(quick()))
  corpse({ coins() }, { hold = true })
  ok(#asked == 0, list(asked))
  closeLoot()
  flip("Fast loot")
  ok(PlunderDB.fast == true and quick()[1] == "[x] Fast loot", list(quick()))
  corpse({ coins() })
  ok(list(looted) == "12 Copper", list(looted))
''',
"clicking Open clams in the list switches opening, and on again looks through the bags": r'''
  login()
  PlunderMinimapButton:Click()
  flip("Open clams")
  ok(PlunderDB.open == false, "saved")
  put(0, 3, { id = 200, hasLoot = true })
  fire("BAG_UPDATE_DELAYED")
  advance(5)
  ok(#used == 0, list(used))
  flip("Open clams")
  advance(5)
  ok(PlunderDB.open == true and list(used) == "Big-mouth Clam", list(used))
''',
"clicking Loot toasts in the list switches the toasts": r'''
  login()
  PlunderMinimapButton:Click()
  flip("Loot toasts")
  getLoot(101)
  ok(PlunderDB.toasts == false and #toasts() == 0, list(toasts()))
  flip("Loot toasts")
  getLoot(101)
  ok(PlunderDB.toasts == true and list(toasts()) == "[Silk Mantle]", list(toasts()))
''',
"clicking Automatic rolls in the list switches them for this character": r'''
  login()
  grouped = true
  PlunderMinimapButton:Click()
  flip("Automatic rolls")
  ok(PlunderCharDB.rolls == true and quick()[4] == "[x] Automatic rolls", list(quick()))
  startRoll(1, 102)
  ok(rolledAs(1) == "greed", rolledAs(1))
  flip("Automatic rolls")
  startRoll(2, 102)
  ok(PlunderCharDB.rolls == false and rolled[2] == nil, rolledAs(2))
''',
"clicking Trade summary switches it off, and back to the way you had it": r'''
  login({ trade = "group" })
  grouped = true
  PlunderMinimapButton:Click()
  ok(quick()[5] == "[x] Trade summary: tell your group", quick()[5])
  flip("Trade summary")
  ok(PlunderDB.trade == "off" and quick()[5] == "[ ] Trade summary", quick()[5])
  openTrade(Bob)
  theyAddMoney(500)
  completeTrade()
  ok(#said == 0, list(said))
  flip("Trade summary")
  ok(PlunderDB.trade == "group" and quick()[5] == "[x] Trade summary: tell your group", quick()[5])
  -- the way you had it is kept over a /reload
  flip("Trade summary")
  local saved = PlunderDB
  login(saved)
  PlunderMinimapButton:Click()
  flip("Trade summary")
  ok(PlunderDB.trade == "group", PlunderDB.trade)
''',
"Trade summary switched off on the settings page comes back the way you had it": r'''
  login({ trade = "me" })
  panel():Show()
  panel().trade:Click()
  choose("Off")
  PlunderMinimapButton:Click()
  flip("Trade summary")
  ok(PlunderDB.trade == "me", PlunderDB.trade)
''',
"Trade summary switched on with nothing remembered whispers": r'''
  login({ trade = "off", tradeWas = "shout" })
  PlunderMinimapButton:Click()
  flip("Trade summary")
  ok(PlunderDB.trade == "whisper", PlunderDB.trade)
''',
"the settings pages follow the list, and the list follows them": r'''
  login()
  panel():Show()
  rollsPage():Show()
  PlunderMinimapButton:Click()
  flip("Fast loot")
  flip("Automatic rolls")
  flip("Trade summary")
  ok(panel().fast.checked == false, "the Fast loot box follows")
  ok(rollsPage().on.checked == true, "the rolls box follows")
  ok(panel().trade:GetText() == "Off", panel().trade:GetText())
  PlunderMinimapButton:Click()
  panel().fast:Click()
  panel().toasts:Click()
  PlunderMinimapButton:Click()
  ok(quick()[1] == "[x] Fast loot" and quick()[3] == "[ ] Loot toasts on screen", list(quick()))
''',
"a click elsewhere or Escape closes the list": r'''
  login()
  PlunderMinimapButton:Click()
  ok(PlunderQuickList.catcher:IsShown(), "nothing catches a click elsewhere")
  PlunderQuickList.catcher:Click()
  ok(PlunderQuickList:IsShown() == false and PlunderQuickList.catcher:IsShown() == false, "still open")
  local escape = false
  for _, name in ipairs(UISpecialFrames) do if name == "PlunderQuickList" then escape = true end end
  ok(escape, "Escape doesn't close it")
  PlunderMinimapButton:Click()
  PlunderQuickList:Hide()   -- what Escape does
  ok(PlunderQuickList.catcher:IsShown() == false, "the catcher stayed after Escape")
''',
"a right-click opens the settings and closes the list": r'''
  login()
  PlunderMinimapButton:Click()
  PlunderMinimapButton:Click("RightButton")
  ok(opened == 77, tostring(opened))
  ok(PlunderQuickList:IsShown() == false, "the list stayed open")
''',
"a right-click in a fight waits and opens the settings afterwards": r'''
  login()
  fighting = true
  out = {}
  PlunderMinimapButton:Click("RightButton")
  ok(opened == nil and printed():find("fight"), printed())
  fighting = false
  fire("PLAYER_REGEN_ENABLED")
  ok(opened == 77, "opened after the fight")
''',
"the list works in a fight": r'''
  login()
  fighting = true
  PlunderMinimapButton:Click()
  flip("Fast loot")
  ok(PlunderDB.fast == false and quick()[1] == "[ ] Fast loot", list(quick()))
''',
"hovering the button shows a plain tooltip of what is on": r'''
  login({ trade = "me" }, { rolls = true })
  local t = tip()
  ok(t:find("^Plunder"), t)
  ok(t:find("Fast loot: on", 1, true) and t:find("Open clams and crates: on", 1, true), t)
  ok(t:find("Loot toasts on screen: on", 1, true) and t:find("Automatic rolls: on", 1, true), t)
  ok(t:find("Trade summary: print it for you", 1, true), t)
  ok(t:find("Left%-click") and t:find("Right%-click") and t:find("Drag"), t)
  PlunderMinimapButton:Click()
  flip("Fast loot")
  flip("Trade summary")
  t = tip()
  ok(t:find("Fast loot: off", 1, true) and t:find("Trade summary: off", 1, true), t)
''',
"the button can be dragged around the minimap, and stays there": r'''
  login()
  local b = PlunderMinimapButton
  b.scripts.OnDragStart(b)
  cursorX, cursorY = 100, 300   -- straight above the minimap's centre
  b.scripts.OnUpdate(b)
  b.scripts.OnDragStop(b)
  ok(b.scripts.OnUpdate == nil, "still following the mouse")
  local x, y = b.point[4], b.point[5]
  ok(math.abs(x) < 1 and y > 70, "at the top: " .. tostring(x) .. ", " .. tostring(y))
  ok(math.abs(PlunderDB.minimap.angle - 90) < 1, tostring(PlunderDB.minimap.angle))
  local saved = PlunderDB
  login(saved)
  x, y = PlunderMinimapButton.point[4], PlunderMinimapButton.point[5]
  ok(math.abs(x) < 1 and y > 70, "after logging back in: " .. tostring(x) .. ", " .. tostring(y))
''',
"starting to drag the button closes the list": r'''
  login()
  local b = PlunderMinimapButton
  PlunderMinimapButton:Click()
  b.scripts.OnDragStart(b)
  ok(PlunderQuickList:IsShown() == false, "the list is in the way while dragging")
''',
"the button can be hidden from the settings page, and stays hidden": r'''
  login()
  panel():Show()
  ok(panel().minimap.checked == true, "the box is ticked to start with")
  panel().minimap:Click()
  ok(PlunderDB.minimap.hide == true and PlunderMinimapButton:IsShown() == false, "still shown")
  local saved = PlunderDB
  login(saved)
  ok(PlunderMinimapButton:IsShown() == false, "shown after logging back in")
  panel():Show()
  ok(panel().minimap.checked == false, "the box is unticked")
  panel().minimap:Click()
  ok(PlunderDB.minimap.hide == false and PlunderMinimapButton:IsShown(), "didn't come back")
''',
"/plunder minimap hides the button and shows it again": r'''
  login()
  panel():Show()
  PlunderMinimapButton:Click()
  local o = cmd("minimap")
  ok(PlunderDB.minimap.hide == true and PlunderMinimapButton:IsShown() == false and o:find("hidden"), o)
  ok(PlunderQuickList:IsShown() == false, "the list stayed without its button")
  ok(panel().minimap.checked == false, "the box follows the command")
  o = cmd("minimap")
  ok(PlunderDB.minimap.hide == false and PlunderMinimapButton:IsShown() and o:find("showing"), o)
  ok(panel().minimap.checked == true, "the box follows the command")
''',
"saved minimap values that make no sense are put right": r'''
  login({ minimap = "left" })
  ok(PlunderDB.minimap.hide == false and type(PlunderDB.minimap.angle) == "number", "repaired")
  ok(PlunderMinimapButton:IsShown(), "shown")
  login({ minimap = { hide = "no", angle = "top" } })
  ok(PlunderDB.minimap.hide == false and type(PlunderDB.minimap.angle) == "number", "repaired")
''',
"a game without a minimap still loads, without the button": r'''
  getmetatable(_G).__index.Minimap = nil   -- where the guard keeps the game's globals
  ok(Minimap == nil, "the mock minimap is still there")
  login()
  ok(PlunderMinimapButton == nil, "made a button with nowhere to put it")
  corpse({ coins() })
  ok(list(looted) == "12 Copper", list(looted))
  local o = cmd("minimap")
  ok(o:find("no minimap"), o)
  panel():Show()
  panel().minimap:Click()
''',

# ---- automatic rolls ----
"automatic rolls are off until you switch them on": r'''
  login()
  grouped = true
  startRoll(1, 102)
  ok(rolled[1] == nil, rolledAs(1))
''',
"the starting rules: greed on greens, but ask for cloth": r'''
  rolling()
  out = {}
  startRoll(1, 102)
  ok(rolledAs(1) == "greed", rolledAs(1))
  ok(printed():find("Greed on %[Rough Hide Belt%]") and printed():find("green or lower"), printed())
  out = {}
  startRoll(2, 101)
  ok(rolled[2] == nil, "cloth: " .. rolledAs(2))
  ok(printed() == "", "being asked needs no chat line: " .. printed())
''',
"the starting rules ask for recipes, mounts, legendaries, bind on pickup and anything blue": r'''
  rolling()
  for r, id in ipairs({ 107, 108, 109, 111, 105, 113 }) do
    startRoll(r, id)
    ok(rolled[r] == nil, items[id].name .. ": " .. rolledAs(r))
  end
''',
"greys, whites and green trade goods are greeded": r'''
  rolling()
  for r, id in ipairs({ 112, 2589, 110 }) do
    startRoll(r, id)
    ok(rolledAs(r) == "greed", items[id].name .. ": " .. rolledAs(r))
  end
''',
"a cloak isn't cloth armor, and a ring is jewelry": r'''
  rolling({ rules = { { when = "armor", value = 1, roll = "pass" }, { when = "armor", value = "jewelry", roll = "need" },
                      { when = "armor", value = "cloak", roll = "greed" } } })
  startRoll(1, 101)
  startRoll(2, 103)
  startRoll(3, 104)
  ok(rolledAs(1) == "pass" and rolledAs(2) == "greed" and rolledAs(3) == "need", rolledAs(1) .. " " .. rolledAs(2) .. " " .. rolledAs(3))
''',
"rules are read from the top: the first that fits wins": r'''
  rolling({ rules = { { when = "quality_max", value = 2, roll = "greed" }, { when = "armor", value = 1, roll = "pass" } } })
  startRoll(1, 101)
  ok(rolledAs(1) == "greed", rolledAs(1))
  rolled = {}
  rolling({ rules = { { when = "armor", value = 1, roll = "pass" }, { when = "quality_max", value = 2, roll = "greed" } } })
  startRoll(1, 101)
  ok(rolledAs(1) == "pass", rolledAs(1))
''',
"every kind of rule fits what it says": r'''
  rolling({ rules = {
    { when = "kind", value = "recipe", roll = "need" },
    { when = "kind", value = "companion", roll = "pass" },
    { when = "kind", value = "trade", roll = "greed" },
    { when = "weapon", value = 1, roll = "need" },
    { when = "weapon", value = -1, roll = "pass" },
    { when = "bind", value = "equip", roll = "greed" },
    { when = "quality_min", value = 3, roll = "pass" },
  } })
  local want = { [107] = "need", [108] = "pass", [110] = "greed", [105] = "need", [112] = "pass", [102] = "greed", [106] = "pass", [200] = "nothing" }
  local r = 0
  for id, roll in pairs(want) do
    r = r + 1
    startRoll(r, id)
    ok(rolledAs(r) == roll, items[id].name .. ": " .. rolledAs(r) .. ", wanted " .. roll)
  end
''',
"nothing fits: you're asked": r'''
  rolling({ rules = { { when = "armor", value = 4, roll = "need" } } })
  startRoll(1, 102)
  ok(rolled[1] == nil, rolledAs(1))
''',
"an item on your list has its own roll, whatever the rules say": r'''
  rolling()
  local o = cmd("roll " .. link(101) .. " need")
  ok(o:find("%[Silk Mantle%]") and o:find("Need"), o)
  ok(PlunderCharDB.items[101] == "need", "saved")
  out = {}
  startRoll(1, 101)
  ok(rolledAs(1) == "need" and printed():find("your list"), rolledAs(1) .. " / " .. printed())
  o = cmd("roll " .. link(101) .. " none")
  ok(PlunderCharDB.items[101] == nil and o:find("list"), o)
  startRoll(2, 101)
  ok(rolled[2] == nil, rolledAs(2))
''',
"/plunder roll with just an item says what would be rolled": r'''
  rolling()
  local o = cmd("roll " .. link(102))
  ok(o:find("%[Rough Hide Belt%]") and o:find("Greed") and o:find("rule 6"), o)
  o = cmd("roll " .. link(101))
  ok(o:find("ask") and o:find("rule 5"), o)
  ok(#rolled == 0, "it only says")
''',
"/plunder roll lists your items, and refuses a word it doesn't know": r'''
  rolling()
  cmd("roll " .. link(110) .. " pass")
  local o = cmd("roll")
  ok(o:find("Bloodvine") and o:find("Pass"), o)
  o = cmd("roll " .. link(110) .. " maybe")
  ok(o:find("need") and o:find("greed") and PlunderCharDB.items[110] == "pass", o)
''',
"a roll the game doesn't offer becomes your call": r'''
  rolling({ rules = { { when = "any", roll = "need" } } })
  out = {}
  startRoll(1, 102, { canNeed = false })
  ok(rolled[1] == nil, rolledAs(1))
  ok(printed():find("%[Rough Hide Belt%]") and printed():find("your call"), printed())
''',
"disenchant is rolled when the game offers it": r'''
  rolling({ rules = { { when = "any", roll = "de" } } })
  startRoll(1, 102, { canDE = true })
  startRoll(2, 102)
  ok(rolledAs(1) == "disenchant" and rolled[2] == nil, rolledAs(1) .. " " .. rolledAs(2))
''',
"a pass rule passes": r'''
  rolling({ rules = { { when = "any", roll = "pass" } } })
  startRoll(1, 102)
  ok(rolledAs(1) == "pass", rolledAs(1))
''',
"never in raids, unless you untick it": r'''
  rolling()
  raid = true
  startRoll(1, 102)
  ok(rolled[1] == nil, rolledAs(1))
  PlunderCharDB.noRaid = false
  startRoll(2, 102)
  ok(rolledAs(2) == "greed", rolledAs(2))
''',
"an item the game can't describe yet is your call": r'''
  rolling({ rules = { { when = "any", roll = "greed" } } })
  rollItems[1] = { id = 102 }
  local real = GetLootRollItemLink
  GetLootRollItemLink = function() return nil end
  fire("START_LOOT_ROLL", 1, 60000)
  ok(rolled[1] == nil, rolledAs(1))
  GetLootRollItemLink = real
  fire("START_LOOT_ROLL", 99, 60000)
  ok(rolled[99] == nil, "a roll that isn't there")
''',
"a rule that rolls on bind on pickup answers the game's question itself": r'''
  rolling({ rules = { { when = "bind", value = "pickup", roll = "greed" } } })
  startRoll(1, 111)
  advance(1)
  ok(rolledAs(1) == "greed" and confirmed[1] == 2, rolledAs(1) .. " / confirmed " .. tostring(confirmed[1]))
  ok(list(popupsHidden) == "CONFIRM_LOOT_ROLL", list(popupsHidden))
''',
"a question about a roll you made yourself is left to you": r'''
  rolling()
  rollItems[5] = { id = 111 }
  fire("CONFIRM_LOOT_ROLL", 5, 1, 0)
  advance(1)
  ok(confirmed[5] == nil and #popupsHidden == 0, "answered for you")
''',
"the line comes under a blank line and Plunder's name, and doesn't say the name again": r'''
  rolling()
  local t = hover(102)
  ok(t:find("^Would roll Greed %(") and not t:find("\n", 1, true), "one line: " .. t)
  ok(tipHeader == "|cffffd100Plunder|r", "the name, in gold: " .. tostring(tipHeader))
  ok(hover(101):find("^Would ask you %("), hover(101))
  ok(hoverMacro(102) == t and tipHeader == "|cffffd100Plunder|r", "a macro that shows the item too: " .. hoverMacro(102))
  grouped = false
  ok(hover(102) == "" and tipHeader == nil and #GameTooltip.added == 0, "alone: nothing at all")
''',
"an item's tooltip says what would be rolled, in a group": r'''
  rolling()
  local t = hover(102)
  ok(tipHeader and t:find("Greed"), t)
  t = hover(101)
  ok(t:find("ask"), t)
  grouped = false
  ok(hover(102) == "", "alone: " .. hover(102))
  grouped = true
  PlunderCharDB.rolls = false
  ok(hover(102) == "", "switched off: " .. hover(102))
''',
"Forever: an item's tooltip says what would be rolled": r'''
  forever()
  rolling()
  local t = hover(102)
  ok(tipHeader and t:find("Greed"), t)
  ok(#(GameTooltip.hooks.OnTooltipSetItem or {}) == 0, "used the old tooltip hook")
''',
"Forever: a macro that shows an item says what would be rolled too": r'''
  forever()
  rolling()
  ok(#macroCalls == 1 and #postCalls == 1, "one call for macros and one for items")
  local t = hoverMacro(102)
  ok(tipHeader and t:find("Greed"), "the macro: " .. t)
  ok(t == hover(102), "the same line as the item's own tooltip: " .. t .. " / " .. hover(102))
  ok(hoverMacro(101):find("ask"), hoverMacro(101))
  grouped = false
  ok(hoverMacro(102) == "", "alone: " .. hoverMacro(102))
  grouped = true
  PlunderCharDB.rolls = false
  ok(hoverMacro(102) == "", "switched off: " .. hoverMacro(102))
''',
"Forever: a macro that shows a spell, or nothing an item can be read from, gets no line": r'''
  forever()
  rolling()
  local kinds = Enum.TooltipDataType
  ok(hoverMacro(102, kinds.Spell) == "", "a spell with an item's number: " .. hoverMacro(102, kinds.Spell))
  local odd = {
    { type = kinds.Macro },
    { type = kinds.Macro, lines = {} },
    { type = kinds.Macro, lines = "Something" },
    { type = kinds.Macro, lines = 7 },
    { type = kinds.Macro, lines = { "Something" } },
    { type = kinds.Macro, lines = { 7 } },
    { type = kinds.Macro, lines = { { leftText = "Something" } } },
    { type = kinds.Macro, lines = { { tooltipType = kinds.Item } } },
    { type = kinds.Macro, lines = { { tooltipType = kinds.Item, tooltipID = "102" } } },
    { type = kinds.Macro, lines = { { tooltipID = 102 } } },
    { type = kinds.Macro, lines = { { tooltipType = SECRET, tooltipID = 102 } } },
    { type = kinds.Macro, lines = { { tooltipType = kinds.Item, tooltipID = SECRET } } },
    { type = kinds.Macro, lines = { SECRET } },
    { type = kinds.Macro, lines = SECRET },
    { type = kinds.Macro, lines = { { leftText = "Something" }, { tooltipType = kinds.Item, tooltipID = 102 } } },
    SECRET, "a macro",
  }
  for i, data in ipairs(odd) do
    ok(hoverMacro(102, nil, data) == "", "odd shape " .. i .. ": " .. list(GameTooltip.added))
  end
  macroCalls[1](GameTooltip, nil)
  ok(#GameTooltip.added == 0, list(GameTooltip.added))
  local other = { AddLine = function(self, t) table.insert(self.added, t) end }
  ok(hoverMacro(102, nil, nil, other) == "", "only the game's main tooltip, as for items: " .. list(other.added))
''',
"a macro that shows an item gets the line by the old hook too": r'''
  rolling()
  local t = hoverMacro(102)
  ok(tipHeader and t:find("Greed") and t == hover(102), t)
  ok(hoverMacro(102, Enum.TooltipDataType.Spell) == "", "not for a spell")
''',
"Forever: a game with no kind of tooltip for macros still does items": r'''
  forever()
  Enum.TooltipDataType.Macro = nil
  rolling()
  ok(#postCalls == 1 and #macroCalls == 0, "asked for items only")
  ok(hover(102):find("Greed"), hover(102))
''',
"Forever: a game that refuses the call for macros still does items": r'''
  forever()
  local add = TooltipDataProcessor.AddTooltipPostCall
  TooltipDataProcessor.AddTooltipPostCall = function(kind, fn)
    if kind == Enum.TooltipDataType.Macro then error("no such kind of tooltip") end
    add(kind, fn)
  end
  rolling()
  ok(hover(102):find("Greed"), hover(102))
  ok(hoverMacro(102) == "", hoverMacro(102))
''',
"Forever: debug says what a macro's tooltip held, once": r'''
  forever()
  rolling()
  local kinds = Enum.TooltipDataType
  hoverMacro(102, kinds.Spell)
  cmd("debug")
  out = {}
  hoverMacro(102, kinds.Spell); hoverMacro(102, kinds.Spell)
  ok(printed() == "Plunder: a macro's tooltip shows no item (kind 1, number 102)", "what was shown with debug off isn't remembered: " .. printed())
  out = {}
  hoverMacro(102); hoverMacro(102)
  ok(printed() == "Plunder: a macro's tooltip shows item 102", printed())
  out = {}
  hoverMacro(102, nil, { type = kinds.Macro, lines = {} })
  ok(printed() == "Plunder: a macro's tooltip shows no item (kind none, number none)", printed())
  out = {}
  hoverMacro(102, nil, { type = kinds.Macro, lines = { { tooltipType = SECRET, tooltipID = SECRET } } })
  ok(printed() == "Plunder: a macro's tooltip shows no item (kind hidden, number hidden)", printed())
  out = {}
  hoverMacro(102, nil, { type = kinds.Macro, lines = { { tooltipType = kinds.Item, tooltipID = "102" } } })
  ok(printed() == "Plunder: a macro's tooltip shows no item (kind 0, number 102)", "a number written as a text: " .. printed())
  -- What can't be read is said as nothing found, not passed over in silence.
  for i, data in ipairs({ SECRET, 7, { lines = SECRET }, { lines = 7 }, { lines = { SECRET } }, { lines = { 7 } } }) do
    hoverMacro(102)
    out = {}
    hoverMacro(102, nil, data)
    ok(printed() == "Plunder: a macro's tooltip shows no item (kind none, number none)", "unreadable " .. i .. ": " .. printed())
  end
  out = {}
  grouped = false
  hoverMacro(101)
  ok(printed() == "Plunder: a macro's tooltip shows item 101", "said alone too, where no line is added: " .. printed())
  cmd("debug")
  out = {}
  hoverMacro(102); hoverMacro(102, kinds.Spell)
  ok(printed() == "", "nothing with debug off: " .. printed())
''',

# ---- the rolls page ----
"the rolls page lists the rules in order": r'''
  login()
  rollsPage():Show()
  local r = rules()
  ok(#r == 7, list(r))
  ok(r[1] == "Kind: Recipe -> Ask me", r[1])
  ok(r[4] == "Binding: Bind on pickup -> Ask me", r[4])
  ok(r[5] == "Armor: Cloth -> Ask me", r[5])
  ok(r[6] == "Quality up to: Green -> Greed", r[6])
  ok(r[7] == "Anything else -> Ask me", r[7])
  ok(rollsPage().on.checked == false and rollsPage().noRaid.checked == true, "the two boxes")
''',
"ticking the boxes switches automatic rolls on, and on in raids": r'''
  login()
  rollsPage():Show()
  rollsPage().on:Click()
  rollsPage().noRaid:Click()
  ok(PlunderCharDB.rolls == true and PlunderCharDB.noRaid == false, "saved")
  raid = true
  startRoll(1, 102)
  ok(rolledAs(1) == "greed", rolledAs(1))
''',
"a rule's roll is changed from its dropdown": r'''
  rolling()
  rollsPage():Show()
  rollsPage().rows[5].roll:Click()
  ok(list(menu()) == "Need | Greed | Pass | Disenchant | Ask me", list(menu()))
  choose("Pass")
  ok(rule(5) == "Armor: Cloth -> Pass", rule(5))
  startRoll(1, 101)
  ok(rolledAs(1) == "pass", rolledAs(1))
''',
"a rule's condition is changed from its two dropdowns": r'''
  rolling()
  rollsPage():Show()
  rollsPage().rows[5].when:Click()
  ok(list(menu()) == "Quality up to | Quality from | Armor | Weapon | Kind | Binding | Anything else", list(menu()))
  choose("Weapon")
  ok(rule(5) == "Weapon: Any weapon -> Ask me", rule(5))
  rollsPage().rows[5].value:Click()
  ok(list(menu()):find("Dagger") and list(menu()):find("Two%-handed axe"), list(menu()))
  choose("Dagger")
  rollsPage().rows[5].roll:Click()
  choose("Need")
  ok(rule(5) == "Weapon: Dagger -> Need", rule(5))
  startRoll(1, 112)
  ok(rolledAs(1) == "need", rolledAs(1))
  rollsPage().rows[5].when:Click()
  choose("Anything else")
  ok(rule(5) == "Anything else -> Need", rule(5))
''',
"rules move up and down, and the order decides": r'''
  rolling()
  rollsPage():Show()
  rollsPage().rows[6].up:Click()
  ok(rule(5) == "Quality up to: Green -> Greed" and rule(6) == "Armor: Cloth -> Ask me", list(rules()))
  startRoll(1, 101)
  ok(rolledAs(1) == "greed", rolledAs(1))
  rollsPage().rows[5].down:Click()
  ok(rule(5) == "Armor: Cloth -> Ask me", list(rules()))
  rollsPage().rows[1].up:Click()
  rollsPage().rows[7].down:Click()
  ok(rule(1) == "Kind: Recipe -> Ask me" and rule(7) == "Anything else -> Ask me", "the ends stay put")
''',
"rules can be removed and added": r'''
  rolling()
  rollsPage():Show()
  rollsPage().rows[5].remove:Click()
  ok(#rules() == 6 and rule(5) == "Quality up to: Green -> Greed", list(rules()))
  startRoll(1, 101)
  ok(rolledAs(1) == "greed", "cloth is greeded now: " .. rolledAs(1))
  rollsPage().add:Click()
  ok(#rules() == 7 and rule(7) == "Anything else -> Ask me", list(rules()))
  ok(#PlunderCharDB.rules == 7, "saved")
''',
"the list stops at twelve rules": r'''
  login()
  rollsPage():Show()
  for i = 1, 10 do rollsPage().add:Click() end
  ok(#rules() == 12 and #PlunderCharDB.rules == 12, "rules: " .. #PlunderCharDB.rules)
  ok(rollsPage().add:IsEnabled() == false, "the button greys out")
  rollsPage().rows[12].remove:Click()
  ok(rollsPage().add:IsEnabled() == true, "and comes back")
''',
"a click outside a dropdown closes it": r'''
  login()
  rollsPage():Show()
  rollsPage().rows[1].roll:Click()
  ok(panel().menu:IsShown() and panel().catcher:IsShown(), "open")
  panel().catcher:Click()
  ok(not panel().menu:IsShown() and not panel().catcher:IsShown(), "closed")
  rollsPage().rows[1].roll:Click()
  rollsPage():Hide()
  ok(not panel().menu:IsShown(), "closed with the page")
''',
"the rolls page lists the items with their own roll": r'''
  rolling()
  cmd("roll " .. link(110) .. " pass")
  rollsPage():Show()
  local t = plain(rollsPage().items:GetText())
  ok(t:find("Bloodvine") and t:find("Pass"), t)
''',

# ---- trades ----
"a finished trade is summed up in a whisper to the other player": r'''
  login()
  openTrade(Bob)
  iAdd(1, 2589, 20)
  iAddMoney(12050)
  theyAdd(1, 101)
  theyAdd(2, 110, 2)
  completeTrade()
  ok(#said == 2, list(said))
  ok(plain(said[1]) == "WHISPER:Bob: I gave you: [Linen Cloth] x20, 1g 20s 50c.", plain(said[1]))
  ok(plain(said[2]) == "WHISPER:Bob: You gave me: [Silk Mantle], [Bloodvine] x2.", plain(said[2]))
''',
"a trade is summed up however the game reports the two presses of Trade": r'''
  login()
  for _, how in ipairs({ "mine", "theirs", "both", "reset", "late" }) do
    said = {}
    openTrade(Bob)
    iAdd(1, 2589, 20)
    theyAdd(1, 101)
    completeTrade(how)
    ok(#said == 2, how .. ": " .. list(said))
    ok(plain(said[1]) == "WHISPER:Bob: I gave you: [Linen Cloth] x20." and plain(said[2]) == "WHISPER:Bob: You gave me: [Silk Mantle].", how .. ": " .. list(said))
  end
''',
"what was put in after a press of Trade is summed up too": r'''
  login()
  openTrade(Bob)
  iAdd(1, 2589, 20)
  iAccept()
  theyAdd(1, 101)  -- a change: both have to press again
  completeTrade("theirs")
  ok(#said == 2 and plain(said[2]) == "WHISPER:Bob: You gave me: [Silk Mantle].", list(said))
''',
"a later press with something in the window always counts, even if the game didn't say Trade was unpressed": r'''
  login()
  openTrade(Bob)
  iAccept()  -- an empty window
  theirs[1] = { id = 101 }
  fire("TRADE_TARGET_ITEM_CHANGED", 1)  -- and no word that Trade is unpressed
  theyAccept()
  theirs = {}
  units.NPC, windowOpen = nil, nil
  fire("TRADE_CLOSED")
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
  ok(#said == 1 and plain(said[1]) == "WHISPER:Bob: You gave me: [Silk Mantle].", "their side: " .. list(said))
  said = {}
  openTrade(Bob)
  theyAccept()
  mine[1] = { id = 2589, count = 20 }
  fire("TRADE_PLAYER_ITEM_CHANGED", 1)
  iAccept()
  mine = {}
  units.NPC, windowOpen = nil, nil
  fire("TRADE_CLOSED")
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
  ok(#said == 1 and plain(said[1]) == "WHISPER:Bob: I gave you: [Linen Cloth] x20.", "your side: " .. list(said))
''',
"a change earlier in the trade doesn't make an empty window at the end count": r'''
  login()
  openTrade(Bob)
  iAdd(1, 2589, 20)
  iAccept()
  theyAdd(1, 101)  -- unpresses both
  completeTrade("late")
  ok(#said == 2, list(said))
''',
"a trade is summed up once": r'''
  login()
  openTrade(Bob)
  theyAdd(1, 101)
  completeTrade()
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
  ok(#said == 1, list(said))
''',
"what was taken out again after a press isn't summed up": r'''
  login()
  cmd("debug")
  openTrade(Bob)
  iAdd(1, 2589, 20)
  theyAdd(1, 101)
  theyAccept()
  theyAdd(1, nil)
  completeTrade()
  ok(#said == 1 and plain(said[1]) == "WHISPER:Bob: I gave you: [Linen Cloth] x20.", list(said))
  said = {}
  openTrade(Bob)
  theyAdd(1, 101)
  theyAccept()
  theyAdd(1, nil)
  out = {}
  completeTrade()
  ok(#said == 0, "an empty trade says nothing: " .. list(said))
  ok(printed():find("the trade is complete and nothing changed hands: no summary", 1, true), printed())
''',
"a trade the game never reported a press for isn't summed up, and debug says so": r'''
  login()
  cmd("debug")
  openTrade(Bob)
  theyAdd(1, 101)
  out = {}
  theirs = {}
  fire("TRADE_TARGET_ITEM_CHANGED", 1)
  units.NPC, windowOpen = nil, nil
  fire("TRADE_CLOSED")
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
  ok(#said == 0, list(said))
  ok(printed() == "Plunder: the trade is complete, but the game never said that either of you pressed Trade: no summary", printed())
''',
"debug says what was in the window at each press of Trade": r'''
  login()
  cmd("debug")
  openTrade(Bob)
  iAdd(1, 2589, 20)
  out = {}
  iAccept()
  ok(printed() == "Plunder: trade: you pressed Trade. You give: [Linen Cloth] x20. They give: nothing.", printed())
  out = {}
  theyAddMoney(500)
  ok(printed() == "Plunder: trade: nobody has Trade pressed now", printed())
  out = {}
  theyAccept()
  ok(printed() == "Plunder: trade: they pressed Trade. You give: [Linen Cloth] x20. They give: 5s.", printed())
  out = {}
  iAccept()
  ok(printed() == "Plunder: trade: both of you pressed Trade. You give: [Linen Cloth] x20. They give: 5s.", printed())
  login()
  openTrade(Bob)
  out = {}
  iAccept()
  ok(printed() == "", "nothing with debug off: " .. printed())
''',
"a 'trade complete' long after the window closed isn't summed up": r'''
  login()
  cmd("debug")
  openTrade(Bob)
  theyAdd(1, 101)
  theyAccept()
  cancelTrade()
  advance(5)
  fire("TRADE_CLOSED")  -- a second one doesn't start the count again
  advance(1)
  out = {}
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
  ok(#said == 0, list(said))
  ok(printed() == "Plunder: a trade is complete, but its window closed 6 seconds ago: no summary", printed())
  openTrade(Bob)
  theyAdd(1, 101)
  theyAccept()
  cancelTrade()
  advance(5)
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
  ok(#said == 1, "five seconds is still this trade: " .. list(said))
''',
"values the game hides for the presses are no press": r'''
  login()
  openTrade(Bob)
  theyAdd(1, 101)
  fire("TRADE_ACCEPT_UPDATE", SECRET, SECRET)
  fire("TRADE_ACCEPT_UPDATE", nil, "1")
  theirs = {}
  units.NPC, windowOpen = nil, nil
  fire("TRADE_CLOSED")
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
  ok(#said == 0, list(said))
  cmd("debug")
  out = {}
  fire("TRADE_ACCEPT_UPDATE", 1, 1)  -- with no trade open
  fire("TRADE_ACCEPT_UPDATE", 0, 0)
  ok(printed() == "", "a press with no trade open is nothing, and no error: " .. printed())
''',
"only the side that gave something gets a line": r'''
  login()
  openTrade(Bob)
  theyAddMoney(500)
  completeTrade()
  ok(#said == 1 and plain(said[1]) == "WHISPER:Bob: You gave me: 5s.", list(said))
''',
"an enchant is named with the item it went on": r'''
  login()
  openTrade(Bob)
  iAdd(7, 105, 1, "Crusader")
  iAddMoney(100000)
  completeTrade()
  ok(plain(said[1]) == "WHISPER:Bob: I gave you: 10g.", plain(said[1]))
  ok(plain(said[2]) == "WHISPER:Bob: You gave me: Crusader on [Stonecutter Axe].", plain(said[2]))
''',
"the item in the last slot isn't counted as traded": r'''
  login()
  openTrade(Bob)
  iAdd(7, 201)
  completeTrade()
  ok(#said == 0, list(said))
''',
"a cancelled trade says nothing": r'''
  login()
  openTrade(Bob)
  theyAdd(1, 101)
  cancelTrade()
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
  ok(#said == 0, list(said))
  openTrade(Bob)
  theyAdd(1, 101)
  theyAccept()
  cancelTrade()
  fire("UI_INFO_MESSAGE", 1, "Trade cancelled.")
  openTrade(Bob)
  cancelTrade()
  fire("UI_INFO_MESSAGE", 1, ERR_TRADE_COMPLETE)
  ok(#said == 0, "the trade before isn't summed up at a later one: " .. list(said))
''',
"the summary can go to your group instead": r'''
  login({ trade = "group" })
  grouped = true
  openTrade(Bob)
  iAdd(1, 2589, 20)
  theyAdd(1, 101)
  completeTrade()
  ok(plain(said[1]) == "PARTY: I gave Bob: [Linen Cloth] x20." and plain(said[2]) == "PARTY: Bob gave me: [Silk Mantle].", list(said))
  said = {}
  raid = true
  openTrade(Bob)
  theyAdd(1, 101)
  completeTrade()
  ok(plain(said[1]) == "RAID: Bob gave me: [Silk Mantle].", list(said))
''',
"with no group, or set to just you, it is printed for you alone": r'''
  login({ trade = "group" })
  out = {}
  openTrade(Bob)
  theyAdd(1, 101)
  completeTrade()
  ok(#said == 0 and printed():find("Bob gave you: %[Silk Mantle%]"), list(said) .. " / " .. printed())
  login({ trade = "me" })
  out = {}
  openTrade(Bob)
  iAdd(1, 2589, 20)
  completeTrade()
  ok(#said == 0 and printed():find("You gave Bob: %[Linen Cloth%] x20"), printed())
''',
"trade summaries switched off: nothing": r'''
  login({ trade = "off" })
  out = {}
  openTrade(Bob)
  theyAdd(1, 101)
  completeTrade()
  ok(#said == 0 and printed() == "", list(said) .. printed())
''',
"a long summary is split so every line fits in chat": r'''
  login()
  openTrade(Bob)
  for i = 1, 6 do theyAdd(i, 109, 5) end
  completeTrade()
  ok(#said >= 2, "lines: " .. #said)
  local n = 0
  for _, line in ipairs(said) do n = n + select(2, line:gsub("Edge of the Ancients", "")) end
  ok(n == 6, "items named: " .. n)
  ok(plain(said[2]):find("^WHISPER:Bob: and: "), plain(said[2]))
''',
"a summary is dropped while chat is locked": r'''
  login()
  lockdown = true
  openTrade(Bob)
  theyAdd(1, 101)
  completeTrade()
  ok(#said == 0 and #blocked == 0, list(blocked))
''',
"Forever: the whisper goes to the first name and surname": r'''
  forever()
  login()
  openTrade({ name = "Ann", second = "Brightwood" })
  theyAdd(1, 101)
  completeTrade()
  ok(plain(said[1]) == "WHISPER:Ann-Brightwood: You gave me: [Silk Mantle].", list(said))
''',
"a trade partner the game won't name is skipped without an error": r'''
  login()
  openTrade({ name = SECRET })
  theyAdd(1, 101)
  completeTrade()
  ok(#said == 0, list(said))
''',

# ---- the settings page ----
"the settings page shows what is saved": r'''
  login({ fast = false, toastGroup = true, toastQuality = 2, trade = "group" })
  panel():Show()
  ok(panel().fast.checked == false and panel().open.checked == true, "looting")
  ok(panel().toasts.checked == true and panel().toastMoney.checked == true and panel().toastGroup.checked == true, "toasts")
  ok(panel().toastQuality:GetText() == "Green and better", panel().toastQuality:GetText())
  ok(panel().trade:GetText() == "Tell your group", panel().trade:GetText())
''',
"ticking boxes on the settings page changes what Plunder does": r'''
  login()
  panel():Show()
  panel().fast:Click()
  panel().open:Click()
  panel().toasts:Click()
  ok(PlunderDB.fast == false and PlunderDB.open == false and PlunderDB.toasts == false, "saved")
  corpse({ coins() }, { hold = true })
  ok(#asked == 0, list(asked))
  panel().toastGroup:Click()
  panel().toastMoney:Click()
  ok(PlunderDB.toastGroup == true and PlunderDB.toastMoney == false, "saved")
''',
"the toast quality and the trade summary are picked from dropdowns": r'''
  login()
  panel():Show()
  panel().toastQuality:Click()
  ok(list(menu()) == "Everything | White and better | Green and better | Blue and better | Purple and better", list(menu()))
  choose("Blue and better")
  ok(PlunderDB.toastQuality == 3 and panel().toastQuality:GetText() == "Blue and better", tostring(PlunderDB.toastQuality))
  panel().trade:Click()
  ok(list(menu()) == "Off | Print it for you | Whisper the other player | Tell your group", list(menu()))
  choose("Print it for you")
  ok(PlunderDB.trade == "me" and panel().trade:GetText() == "Print it for you", PlunderDB.trade)
''',
"with the game's Auto Loot off, the page says so and offers to switch it on": r'''
  login()
  panel():Show()
  ok(panel().autoLoot:IsShown() == false, "no button while Auto Loot is on")
  panel():Hide()
  cvars.autoLootDefault = "0"
  panel():Show()
  ok(panel().autoLoot:IsShown(), "the button shows")
  panel().autoLoot:Click()
  ok(cvars.autoLootDefault == "1" and panel().autoLoot:IsShown() == false, "switched on, and the button goes")
''',

# ---- commands ----
"/plunder opens the settings": r'''
  login()
  cmd("")
  ok(opened == 77, tostring(opened))
''',
"/plunder rolls opens the rolls page": r'''
  login()
  cmd("rolls")
  ok(opened == 78, tostring(opened))
''',
"/plunder in a fight waits and opens the settings afterwards": r'''
  login()
  fighting = true
  local o = cmd("")
  ok(opened == nil and o:find("fight"), o)
  fighting = false
  fire("PLAYER_REGEN_ENABLED")
  ok(opened == 77, "opened after the fight")
''',
"/plunder help lists the commands": r'''
  login()
  local o = cmd("help")
  for _, word in ipairs({ "/plunder rolls", "/plunder roll ", "/plunder leave", "/plunder move", "/plunder minimap", "/plunder test", "/plunder debug" }) do
    ok(o:find(word, 1, true), "no " .. word .. " in: " .. o)
  end
''',
"an unknown command says so": r'''
  login()
  local o = cmd("dance")
  ok(o:find("no command called dance") and o:find("/plunder help", 1, true), o)
''',

# ---- debug ----
"/plunder debug prints what it sees and why it holds back": r'''
  login()
  local o = cmd("debug")
  ok(o:find("debug on"), o)
  out = {}
  corpse({ coins(), { kind = 1, name = "Silk Mantle", quality = 2, locked = true } }, { hold = true })
  ok(printed():find("Silk Mantle") and printed():find("locked"), printed())
  closeLoot()
  out = {}
  fighting = true
  put(0, 3, { id = 200, hasLoot = true })
  fire("BAG_UPDATE_DELAYED")
  advance(2)
  ok(printed():find("fight"), printed())
''',
"debug is saved, shown on the settings page, and says so at login": r'''
  login()
  ok(PlunderDB.debug == false, "off to start with")
  panel():Show()
  ok(panel().debug.checked == false, "the box is unticked")
  panel().debug:Click()
  ok(PlunderDB.debug == true and printed():find("debug on"), printed())
  local saved = PlunderDB
  out = {}
  login(saved)
  local o = printed()
  ok(o:find("debug is on", 1, true) and o:find("/plunder debug", 1, true), o)
  ok(select(2, o:gsub("\n", "\n")) == 0, "one line at login: " .. o)
  panel():Show()
  ok(panel().debug.checked == true, "the box is ticked")
  ok(cmd("debug"):find("debug off"), "off")
  ok(panel().debug.checked == false, "the box follows the command")
''',
"login prints nothing unless debug is on": r'''
  out = {}
  login()
  ok(printed() == "", printed())
  login({ debug = "yes" })
  ok(PlunderDB.debug == false and printed() == "", "a debug value that isn't on or off counts as off")
''',
"/plunder says so if loading failed": r'''
  login()
  events = {}
  assert(loadstring(ADDON_SRC, "Plunder.lua"))("Plunder")
  ok(cmd("test"):find("didn't finish loading"), cmd("test"))
''',
"a game missing the newer functions still loads": r'''
  C_TooltipInfo, TooltipDataProcessor, C_PartyInfo, GetLootThreshold, StaticPopup_Hide = nil, nil, nil, nil, nil
  GetCVarBool = nil
  login()
  corpse({ coins() })
  ok(list(looted) == "12 Copper", list(looted))
  ok(cmd("help"):find("/plunder test", 1, true), "commands work")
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
        L.execute('assert(#violations == 0, "the addon did something the game punishes: " .. table.concat(violations, "; "))')
        print("PASS", name)
    except Exception as e:
        failed += 1
        print("FAIL", name, "->", str(e).splitlines()[0])
print("failed:", failed)
sys.exit(1 if failed else 0)

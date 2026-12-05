-- Hattip: says thanks for you. When another player buffs you, resurrects
-- you, summons you or hands you something in a trade, they get an emote,
-- and a whisper if you want one.
local ADDON = ...

local db              -- HattipDB: settings, shared by the account
local category, panel -- our page in the game's settings window
local debugging = false
local switchDebug     -- switches debug on or off, from /hattip debug or the settings page

local function say(fmt, ...) print("|cffe0b050Hattip|r: " .. format(fmt, ...)) end
local function dbg(fmt, ...) if debugging then say("|cff999999" .. fmt .. "|r", ...) end end

-- Forever hides some values from addons at restricted moments ("secret
-- values"). They can't be compared or used as keys, so anything that might
-- be one is checked first. Classic Era has no issecretvalue.
local function isSecret(v) return issecretvalue ~= nil and issecretvalue(v) end
local function text(v) if not isSecret(v) and type(v) == "string" and v ~= "" then return v end end
local function number(v) if not isSecret(v) and type(v) == "number" then return v end end

---------------------------------------------------------------------------
-- Settings
--
-- Each kind of help has its own row: whether to thank for it at all, the
-- emote, and a whisper with its message. every is how many minutes pass
-- before the same player is thanked again for buffs or for trades.
---------------------------------------------------------------------------
local KINDS = { "buff", "res", "summon", "trade" }
local HEADING = { buff = "Buffs", res = "Resurrections", summon = "Summons", trade = "Trades" }
-- What {buff} stands for in a message that isn't about a buff.
local WHAT = { res = "the resurrection", summon = "the summon", trade = "the trade" }
local DEFAULTS = {
  buff   = { on = true, emote = "THANK", whisper = false, message = "Thanks for {buff}, {name}!" },
  res    = { on = true, emote = "THANK", whisper = true, message = "Thanks for the res, {name}!" },
  summon = { on = true, emote = "THANK", whisper = true, message = "Thanks for the summon, {name}!" },
  trade  = { on = true, emote = "THANK", whisper = false, message = "Thanks, {name}!" },
}
local EVERY, MAX_EVERY = 5, 60  -- minutes

-- Emotes to pick from, in order: the game's token and its label. "" is no
-- emote.
local EMOTES = {
  { "", "None" },
  { "THANK", "Thank" },
  { "APPLAUD", "Applaud" },
  { "BOW", "Bow" },
  { "CHEER", "Cheer" },
  { "CLAP", "Clap" },
  { "CURTSEY", "Curtsey" },
  { "HAIL", "Hail" },
  { "HUG", "Hug" },
  { "KISS", "Kiss" },
  { "KNEEL", "Kneel" },
  { "PRAISE", "Praise" },
  { "SALUTE", "Salute" },
  { "SMILE", "Smile" },
  { "WAVE", "Wave" },
}

-- Storied used to whisper thanks for resurrections and summons. The first
-- time Hattip loads it takes over that switch and the two messages, so
-- nothing has to be typed again. Storied's own saved data is left alone.
local function fromStoried()
  local s = rawget(_G, "StoriedDB")
  if type(s) ~= "table" then return end
  if type(s.thanks) == "boolean" then
    db.res.whisper, db.summon.whisper = s.thanks, s.thanks
  end
  if type(s.thanksRes) == "string" then db.res.message = s.thanksRes end
  if type(s.thanksSummon) == "string" then db.summon.message = s.thanksSummon end
  if s.thanks ~= nil then db.storied = true end
end

local function loadSettings()
  local first = type(HattipDB) ~= "table"
  if first then HattipDB = {} end
  db = HattipDB
  for _, kind in ipairs(KINDS) do
    if type(db[kind]) ~= "table" then db[kind] = {} end
    for k, v in pairs(DEFAULTS[kind]) do
      if type(db[kind][k]) ~= type(v) then db[kind][k] = v end
    end
  end
  if type(db.every) ~= "number" or db.every < 0 or db.every > MAX_EVERY then db.every = EVERY end
  db.debug = db.debug == true   -- saved, so it is still on after a /reload
  debugging = db.debug
  if first then fromStoried() end
end

---------------------------------------------------------------------------
-- Who is who
--
-- A player to thank is { name, to, spoken, guid, written }: the first name
-- for messages (and after an emote on Classic Era, where a realm isn't
-- understood there), the name a whisper is sent to, the name as it is typed
-- after an emote on Forever, their character ID when the game gave one, and
-- the name as an event wrote it. The second value of UnitName is the realm
-- on Classic Era (when it isn't yours) and the surname on Forever.
-- "First-Second" is what a whisper takes; "First Surname" is what Forever's
-- emotes take.
---------------------------------------------------------------------------
local myGUID

local function firstName(name) return name:match("^[^%s%-]+") or name end

-- The player under unit, or nil when the game won't name them.
local function unitPerson(unit)
  local ok, first, second = pcall(UnitName, unit)
  first = ok and text(first)
  if not first then return end
  second = text(second)
  local okID, guid = pcall(UnitGUID, unit)
  return { name = firstName(first), to = second and (first .. "-" .. second) or first,
           spoken = second and (first .. " " .. second) or first, guid = okID and text(guid) or nil }
end

-- A player known only by a name the game wrote: "Bob", "Bob-Realm" or, on
-- Forever, "First Surname".
local function namedPerson(name)
  name = text(name)
  if not name then return end
  return { name = firstName(name), to = (name:gsub(" ", "-")), spoken = name, written = name }
end

-- A player known by character ID alone, if the game can name them (it can
-- once it has met them). Not seen in game: whether Forever gives the surname
-- as a second value, as UnitName does, or after a space. Both are read.
local function guidPerson(guid)
  if not GetPlayerInfoByGUID then return end
  local ok, _, _, _, _, _, name, second = pcall(GetPlayerInfoByGUID, guid)
  name = ok and text(name)
  if not name then return end
  second = text(second)
  local person = second and { name = firstName(name), to = name .. "-" .. second, spoken = name .. " " .. second }
    or namedPerson(name)
  person.guid = guid
  return person
end

-- Is the player under unit this person? By character ID when both have one.
local function sameUnit(unit, person)
  if not UnitExists(unit) or not UnitIsPlayer(unit) then return false end
  local guid = text(UnitGUID(unit))
  if person.guid and guid then return guid == person.guid end
  local first, second = UnitName(unit)
  first, second = text(first), text(second)
  if not first then return false end
  local w = person.written or person.to
  return w == first or (second ~= nil and (w == first .. " " .. second or w == first .. "-" .. second))
end

local function isUnit(unit, person)
  local ok, same = pcall(sameUnit, unit, person)
  return ok and same == true
end

-- Every unit the game might have this player under.
local SEEN_UNITS = { "target", "focus", "mouseover" }
for i = 1, 4 do SEEN_UNITS[#SEEN_UNITS + 1] = "party" .. i end
for i = 1, 40 do SEEN_UNITS[#SEEN_UNITS + 1] = "raid" .. i end
for i = 1, 40 do SEEN_UNITS[#SEEN_UNITS + 1] = "nameplate" .. i end

local function findUnit(person)
  for _, unit in ipairs(SEEN_UNITS) do
    if isUnit(unit, person) then return unit end
  end
end

local function inGroup(person)
  local prefix, n = "party", 4
  if IsInRaid() then prefix, n = "raid", 40 end
  for i = 1, n do
    if isUnit(prefix .. i, person) then return true end
  end
  return false
end

-- The unit the game has this player under right now, if any. A player known
-- only by name learns their character ID and whisper name from it.
local function complete(person)
  local unit = findUnit(person)
  local seen = unit and unitPerson(unit)
  if seen then
    person.guid = seen.guid or person.guid
    person.to, person.spoken = seen.to, seen.spoken
  end
  return unit
end

---------------------------------------------------------------------------
-- Thanking
--
-- The emote is always the game's own, aimed at the player, so that they
-- read "Zaphiruz thanks you." A written emote line ("Zaphiruz thanks Bob.")
-- shows them their own name instead, and Forever blocks those anyway.
--
-- The game takes who to aim at as the words after the emote. Your target
-- needs none. On Forever a name does it for a player standing nearby:
-- "/thank First Surname" gave "You thank First Surname." with them
-- untargeted (seen in game). On Classic Era the emote goes through the unit
-- the game has the player under (a nameplate, your group, your mouse
-- pointer) when there is one, and otherwise by their name without a realm.
-- Not seen in game yet: either of those on Classic Era. A name the game
-- can't place gives an emote aimed at nobody, and with debug on the line
-- the game showed is printed, so it can be told apart.
---------------------------------------------------------------------------
local THANK_DELAY = 1.5            -- seconds before thanking, so it doesn't look instant
local SETTLE = 2                   -- seconds after a loading screen before thanking
local LOADING_MAX = 120            -- seconds a loading screen is believed to last at most
local RETRY_EVERY, RETRIES = 5, 3  -- seconds between tries of a whisper, tries after the first
local MAX_CHAT = 255               -- the game's limit for one chat line
local THROTTLED = { buff = true, trade = true }  -- kinds the minutes setting applies to
local MAX_REMEMBERED = 300

local EMOTE_ECHO = 3               -- seconds in which the game shows your emote back

local onForever = (select(4, GetBuildInfo()) or 0) >= 16000
local emoted                       -- when the last emote went out, for the debug line

local last, lastCount = {}, 0      -- "kind:who" -> when they were last thanked for it
local loadingSince, loadedAt       -- a loading screen that is up, and when the last one ended
local startedAt = GetTime()        -- Hattip itself loads behind one: signing in, or /reload
local held = {}                    -- thanks waiting for a loading screen to finish

local function chatLocked()
  return C_ChatInfo ~= nil and C_ChatInfo.InChatMessagingLockdown ~= nil and C_ChatInfo.InChatMessagingLockdown()
end

local function sendChat(msg, channel, to)
  local send = (C_ChatInfo and C_ChatInfo.SendChatMessage) or SendChatMessage
  return send ~= nil and (pcall(send, msg, channel, nil, to))
end

-- A whisper that can't go out now (chat is locked during a boss fight, or the
-- game refuses it) is tried again a few times. attempt() returns true when
-- it's dealt with, or false and why when it should be tried again.
local function deliver(what, attempt, try)
  try = try or 0
  local done, why = attempt()
  if done then return end
  if try >= RETRIES then
    dbg("%s: gave up after %d tries (%s)", what, try + 1, why)
    return
  end
  dbg("%s waits (%s): try %d of %d in %ds", what, why, try + 1, RETRIES, RETRY_EVERY)
  C_Timer.After(RETRY_EVERY, function() deliver(what, attempt, try + 1) end)
end

-- unit is where the game has the player right now, if anywhere.
local function emoteAt(token, person, unit)
  local emote = (C_ChatInfo and C_ChatInfo.PerformEmote) or DoEmote
  if not emote then
    dbg("this game has no way for an addon to emote: no emote")
    return
  end
  local slash = "/" .. token:lower()
  emoted = GetTime()
  if unit == "target" then
    dbg("%s at %s, your target", slash, person.name)
    pcall(emote, token)
  elseif unit and not onForever then
    dbg("%s at %s, aimed through %s", slash, person.name, unit)
    pcall(emote, token, unit)
  else
    local name = onForever and person.spoken or person.name
    dbg("%s %s (aimed by name: they need to be nearby)", slash, name)
    pcall(emote, token, name)
  end
end

-- Your own emote coming back from the game, just after Hattip sent one: with
-- debug on, the line is printed, which shows whether it found the player.
local function emoteShown(msg, _, _, _, _, _, _, _, _, _, _, guid)
  if not (debugging and emoted and GetTime() - emoted <= EMOTE_ECHO) then return end
  if not myGUID or text(guid) ~= myGUID then return end
  emoted = nil
  dbg("the game showed: %s", text(msg) or "(hidden)")
end

-- A message with {name} and {buff} filled in.
local function fill(message, name, what)
  local msg = message:gsub("{name}", function() return name end)
  msg = msg:gsub("{buff}", function() return what end)
  return msg
end

local function perform(kind, person, what)
  local cfg = db[kind]
  if not cfg.on then return end
  local unit = complete(person)
  if cfg.emote ~= "" then emoteAt(cfg.emote, person, unit) end
  if not cfg.whisper then return end
  local msg = fill(cfg.message, person.name, what)
  if strtrim(msg) == "" then return end
  if #msg > MAX_CHAT then
    dbg("the whisper for %s is too long for chat, not sent", person.name)
    return
  end
  deliver("the whisper to " .. person.name, function()
    if chatLocked() then return false, "chat is locked" end
    if not sendChat(msg, "WHISPER", person.to) then return false, "the game refused it" end
    dbg("whispered %s: %s", person.to, msg)
    return true
  end)
end

local function isLoading()
  return loadingSince ~= nil and GetTime() - loadingSince < LOADING_MAX
end

-- Is the world still loading, or only just loaded? True from the moment
-- Hattip loads until its first loading screen has come down and settled.
local function worldLoading()
  if isLoading() then return true end
  if loadedAt then return GetTime() - loadedAt < SETTLE end
  return GetTime() - startedAt < LOADING_MAX
end

-- Run fn now, or once the loading screen is gone and the world has settled.
local function whenSettled(fn)
  if isLoading() then
    held[#held + 1] = fn
  elseif loadedAt and GetTime() - loadedAt < SETTLE then
    C_Timer.After(SETTLE, fn)
  else
    fn()
  end
end

local function loadingEnded()
  loadingSince, loadedAt = nil, GetTime()
  if #held == 0 then return end
  local waiting = held
  held = {}
  C_Timer.After(SETTLE, function()
    for _, fn in ipairs(waiting) do pcall(fn) end
  end)
end

-- Thank person for kind of help, a moment from now. what is the buff's name,
-- or the words {buff} stands for.
local function thank(kind, person, what)
  if not db[kind].on then
    dbg("%s: %s are switched off, so no thanks", person.name, HEADING[kind]:lower())
    return
  end
  if THROTTLED[kind] and db.every > 0 then
    local key = kind .. ":" .. (person.guid or person.to)
    local at = last[key]
    if at and GetTime() - at < db.every * 60 then
      dbg("%s was thanked for %s %d min ago: not again yet", person.name, kind == "buff" and "a buff" or "a trade",
        math.floor((GetTime() - at) / 60))
      return
    end
    if not at then
      if lastCount >= MAX_REMEMBERED then last, lastCount = {}, 0 end
      lastCount = lastCount + 1
    end
    last[key] = GetTime()
  end
  C_Timer.After(THANK_DELAY, function()
    whenSettled(function() perform(kind, person, what) end)
  end)
end

---------------------------------------------------------------------------
-- Buffs
--
-- Classic Era's combat log names whoever casts a buff on you. Forever has no
-- combat log for addons: there a new buff says who cast it as a unit, when
-- the game has one for them (your target, mouseover, a nameplate, your
-- group), and otherwise the buff can be asked for the caster's character ID
-- (from Blizzard's documentation, not seen in game), which the game can turn
-- into a name. Only buffs that last a while are thanked for, so
-- shields, heals over time and auras don't count. Nor do totems: a totem's
-- buff comes from the totem, which isn't a player, and where a game names
-- the shaman instead it has no length of its own.
---------------------------------------------------------------------------
local MIN_BUFF = 300   -- seconds a buff must last
local NEW_BUFF = 5     -- seconds of a buff that may be gone when the game lists it as new
local BUFF_LOOK = 0.5  -- seconds from the combat log line to looking at your buffs
local MAX_BUFFS = 40

local getCombatLog = (C_CombatLog and C_CombatLog.GetCurrentEventInfo) or CombatLogGetCurrentEventInfo

local function auraAt(i)
  if C_UnitAuras and C_UnitAuras.GetAuraDataByIndex then
    return C_UnitAuras.GetAuraDataByIndex("player", i, "HELPFUL")
  end
  if UnitAura then
    local name, _, _, _, duration, _, _, _, _, spellId = UnitAura("player", i, "HELPFUL")
    if name then return { name = name, duration = duration, spellId = spellId } end
  end
end

-- How long the buff on you lasts in all, or nil if you don't have it.
local function buffDuration(spellId, spellName)
  for i = 1, MAX_BUFFS do
    local a = auraAt(i)
    if not a then return end
    local id = number(a.spellId)
    if (id and id == spellId) or (not id and text(a.name) == spellName) then return number(a.duration) end
  end
end

local function buffSeen(person, spell, duration)
  if not duration then
    dbg("%s buffed you with %s, but it's gone again or its length is hidden: no thanks", person.name, spell)
  elseif duration == 0 then
    dbg("%s gave you %s, which doesn't run out (an aura or a totem): no thanks", person.name, spell)
  elseif duration < MIN_BUFF then
    dbg("%s buffed you with %s, which lasts %ds: too short to thank for", person.name, spell, duration)
  else
    dbg("%s buffed you with %s", person.name, spell)
    thank("buff", person, spell)
  end
end

local function onCombatLog()
  local _, sub, _, sourceGUID, sourceName, _, _, destGUID, _, _, _, spellId, spellName, _, auraType = getCombatLog()
  if (sub ~= "SPELL_AURA_APPLIED" and sub ~= "SPELL_AURA_REFRESH") or auraType ~= "BUFF" then return end
  if not myGUID or destGUID ~= myGUID or sourceGUID == myGUID then return end
  sourceGUID = text(sourceGUID)
  if not sourceGUID then return end
  if not sourceGUID:find("^Player%-") then
    dbg("%s came from %s, which isn't a player (a totem, pet or creature): no thanks",
      text(spellName) or "a buff", text(sourceName) or "something")
    return
  end
  local person = namedPerson(sourceName)
  if not (person and db.buff.on) then return end
  person.guid = sourceGUID
  spellId, spellName = number(spellId), text(spellName) or "the buff"
  if inGroup(person) then
    dbg("%s buffed you with %s: in your group, so no thanks", person.name, spellName)
    return
  end
  -- The buff may not be on your list yet when the combat log line arrives.
  C_Timer.After(BUFF_LOOK, function()
    buffSeen(person, spellName, buffDuration(spellId, spellName))
  end)
end

-- Who cast a buff the game gave no unit for, from the buff itself.
local function casterOf(a, spell)
  local get = C_UnitAuras and C_UnitAuras.GetAuraCasterGUID
  local instance = number(a.auraInstanceID)
  if not (get and instance) then
    dbg("%s: the game didn't say who cast it", spell)
    return
  end
  local ok, guid = pcall(get, "player", instance)
  if ok and isSecret(guid) then
    dbg("%s: who cast it is hidden right now", spell)
    return
  end
  guid = ok and text(guid)
  if not guid then
    dbg("%s: the game didn't say who cast it", spell)
    return
  end
  if guid == myGUID then return end
  if not guid:find("^Player%-") then
    dbg("%s came from something that isn't a player (a totem, pet or creature): no thanks", spell)
    return
  end
  local person = guidPerson(guid)
  if not person then
    dbg("%s: the game knows who cast it but can't give their name yet: no thanks", spell)
    return
  end
  dbg("%s: no unit for whoever cast it, so they were found through the buff: %s", spell, person.spoken)
  return person
end

local function onNewAura(a)
  if isSecret(a) or type(a) ~= "table" then return end
  local helpful = a.isHelpful
  if isSecret(helpful) or not helpful then return end
  local spell = text(a.name)
  if not spell then return end
  -- After signing in, /reload or a loading screen the game lists the buffs
  -- you already have as if they were new. Whoever cast those may be long
  -- gone, and an emote aimed at them goes to "everyone around you".
  if worldLoading() then
    dbg("%s was listed while the world was loading, so it isn't new: no thanks", spell)
    return
  end
  local length, ends = number(a.duration), number(a.expirationTime)
  if length and ends and length > 0 and ends > 0 then
    local gone = length - (ends - GetTime())
    if gone > NEW_BUFF then
      dbg("%s was already on you (%d s of it gone), so it isn't new: no thanks", spell, gone)
      return
    end
  end
  local unit = a.sourceUnit
  if isSecret(unit) then
    dbg("%s: who cast it is hidden right now", spell)
    return
  end
  unit = text(unit)
  local person
  if unit then
    if UnitIsUnit(unit, "player") then return end
    if not UnitIsPlayer(unit) then
      dbg("%s came from %s, which isn't a player (a totem, pet or creature): no thanks", spell,
        text((UnitName(unit))) or "something")
      return
    end
    person = unitPerson(unit)
  else
    person = casterOf(a, spell)
  end
  if not (person and db.buff.on) then return end
  if inGroup(person) then
    dbg("%s buffed you with %s: in your group, so no thanks", person.name, spell)
    return
  end
  local duration = a.duration
  if isSecret(duration) then duration = nil end
  buffSeen(person, spell, number(duration))
end

local function onAuras(unit, info)
  if unit ~= "player" or isSecret(info) or type(info) ~= "table" then return end
  local added = info.addedAuras
  if isSecret(added) or type(added) ~= "table" then return end
  for _, a in ipairs(added) do
    local ok, err = pcall(onNewAura, a)
    if not ok then dbg("a new buff couldn't be read: %s", tostring(err)) end
  end
end

---------------------------------------------------------------------------
-- Resurrections and summons
--
-- An offer names who it's from. It's thanked for once you accept it.
---------------------------------------------------------------------------
local OFFER_WAIT = 120  -- seconds an offer stays open

local offers = {}  -- "res" / "summon" -> { name, at }

local function offered(kind, name)
  offers[kind] = { name = text(name), at = GetTime() }
end

local function accepted(kind)
  local o = offers[kind]
  offers[kind] = nil
  if not (o and o.name) or GetTime() - o.at > OFFER_WAIT then return end
  local person = namedPerson(o.name)
  if not person then return end
  dbg("you accepted %s from %s", WHAT[kind], o.name)
  thank(kind, person, WHAT[kind])
end

---------------------------------------------------------------------------
-- Trades
--
-- A finished trade is thanked for when the other player put something in:
-- an item, gold, or their work on the item in your "will not be traded"
-- slot (an enchant or a picked lock). What's in the window is read as it
-- changes, and kept from the moment both sides accept: the slots empty as
-- the items change hands.
---------------------------------------------------------------------------
local ENCHANT_SLOT = TRADE_ENCHANT_SLOT or 7
local RECENT = 3  -- seconds from the window closing to the game saying the trade is complete

local trade  -- { who, gave, locked, closed }

local function readTrade()
  if not trade or trade.closed or trade.locked then return end
  trade.who = trade.who or unitPerson("NPC")
  local gave
  for i = 1, ENCHANT_SLOT - 1 do
    if text((GetTradeTargetItemInfo(i))) then gave = "an item" break end
  end
  if not gave and GetTargetTradeMoney and (number(GetTargetTradeMoney()) or 0) > 0 then gave = "gold" end
  if not gave and text((GetTradePlayerItemInfo(ENCHANT_SLOT))) then gave = "work on your item" end
  trade.gave = gave
end

local function onAcceptUpdate(mine, theirs)
  if not trade then return end
  trade.locked = false
  readTrade()
  trade.locked = number(mine) == 1 and number(theirs) == 1
end

local function finishTrade()
  local t = trade
  trade = nil
  if not t or (t.closed and GetTime() - t.closed >= RECENT) then return end
  if not t.who then
    dbg("a trade finished, but the game didn't say who with: no thanks")
  elseif not t.gave then
    dbg("the trade with %s finished: they gave you nothing, so no thanks", t.who.name)
  else
    dbg("the trade with %s finished: they gave you %s", t.who.name, t.gave)
    thank("trade", t.who, WHAT.trade)
  end
end

---------------------------------------------------------------------------
-- Settings panel (Options > AddOns > Hattip)
--
-- Each kind has a tick box, an Emote dropdown, and a Whisper tick box with
-- its message. The dropdown is Hattip's own frame, because Blizzard's
-- dropdown templates differ between the two games: it opens one menu, and a
-- sheet under the menu catches a click anywhere else and closes it.
---------------------------------------------------------------------------
local MAX_MESSAGE = 200  -- letters, leaving room for a name and a buff
local MENU_WIDTH, MENU_LINE = 150, 18
local GOLD = "|cffffd100"
local ARROW_DOWN = "Interface\\Buttons\\UI-ScrollBar-ScrollDownButton-Up"

local function emoteLabel(token)
  for _, e in ipairs(EMOTES) do
    if e[1] == token then return e[2] end
  end
  return token:sub(1, 1) .. token:sub(2):lower()
end

local function closeMenu()
  panel.menu:Hide()
  panel.catcher:Hide()
end

-- Open the emote menu under a row's dropdown, or close it if it's that one.
local function openMenu(kind)
  local menu = panel.menu
  if menu:IsShown() and menu.kind == kind then
    closeMenu()
    return
  end
  menu.kind = kind
  for i, item in ipairs(menu.items) do
    local e = EMOTES[i]
    item:SetText(e[1] == db[kind].emote and (GOLD .. e[2] .. "|r") or e[2])
  end
  menu:ClearAllPoints()
  menu:SetPoint("TOPLEFT", panel.rows[kind].emote, "BOTTOMLEFT", 0, -2)
  panel.catcher:Show()
  menu:Show()
end

local function refreshPanel()
  for _, kind in ipairs(KINDS) do
    local row, cfg = panel.rows[kind], db[kind]
    row.check:SetChecked(cfg.on)
    row.emote:SetText(emoteLabel(cfg.emote))
    row.whisper:SetChecked(cfg.whisper)
    row.message:SetText(cfg.message)
  end
  panel.every:SetText(tostring(db.every))
  panel.debug:SetChecked(debugging)
end

local function buildMenu()
  panel.catcher = CreateFrame("Button", nil, panel)
  panel.catcher:SetAllPoints(UIParent)
  panel.catcher:SetFrameStrata("FULLSCREEN_DIALOG")
  panel.catcher:SetFrameLevel(100)
  panel.catcher:RegisterForClicks("AnyUp")
  panel.catcher:SetScript("OnClick", closeMenu)
  panel.catcher:Hide()

  local menu = CreateFrame("Frame", nil, panel)
  menu:SetFrameStrata("FULLSCREEN_DIALOG")
  menu:SetFrameLevel(110)
  menu:SetClampedToScreen(true)
  menu:EnableMouse(true)
  menu:SetSize(MENU_WIDTH, #EMOTES * MENU_LINE + 8)
  menu:Hide()
  local edge = menu:CreateTexture(nil, "BACKGROUND")
  edge:SetAllPoints()
  edge:SetColorTexture(0.6, 0.5, 0.2, 1)
  local back = menu:CreateTexture(nil, "BORDER")
  back:SetPoint("TOPLEFT", 1, -1)
  back:SetPoint("BOTTOMRIGHT", -1, 1)
  back:SetColorTexture(0.05, 0.05, 0.05, 1)
  menu.kind = KINDS[1]
  menu.items = {}
  for i, e in ipairs(EMOTES) do
    local item = CreateFrame("Button", nil, menu)
    item:SetSize(MENU_WIDTH - 8, MENU_LINE)
    item:SetPoint("TOPLEFT", 4, -4 - (i - 1) * MENU_LINE)
    item:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
    item:SetNormalFontObject("GameFontHighlightSmall")
    item:SetText(e[2])
    local label = item:GetFontString()
    if type(label) == "table" then
      label:ClearAllPoints()
      label:SetPoint("LEFT", 6, 0)
      label:SetPoint("RIGHT", -6, 0)
      label:SetJustifyH("LEFT")
    end
    item:SetScript("OnClick", function()
      local kind = menu.kind
      db[kind].emote = e[1]
      closeMenu()
      panel.rows[kind].emote:SetText(e[2])
    end)
    menu.items[i] = item
  end
  panel.menu = menu
end

local function buildPanel()
  panel = CreateFrame("Frame", "HattipPanel")
  panel.rows = {}

  local WIDTH = 600  -- what the notes wrap to
  local title = panel:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
  title:SetPoint("TOPLEFT", 16, -16)
  title:SetText("Hattip")
  local intro = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  intro:SetPoint("TOPLEFT", title, "BOTTOMLEFT", 0, -8)
  intro:SetWidth(WIDTH)
  intro:SetJustifyH("LEFT")
  intro:SetText("Who gets a thank-you, and how. A whisper can use {name} for their name, and {buff} for the buff. "
                .. "Buffs from your own group aren't thanked, nor are totems, auras or anything shorter than five minutes.")

  -- Two lines for each kind: the tick box, its name and the emote, then the
  -- whisper under them.
  local x = { check = 16, name = 46, label = 170, drop = 214, whisper = 42, said = 72, box = 146 }
  local TOP, KIND_HEIGHT, LINE = -84, 62, 26
  for i, kind in ipairs(KINDS) do
    local y = TOP - (i - 1) * KIND_HEIGHT
    local row = {}

    row.check = CreateFrame("CheckButton", nil, panel, "UICheckButtonTemplate")
    row.check:SetPoint("TOPLEFT", x.check, y + 4)
    row.check:SetScript("OnClick", function(self) db[kind].on = self:GetChecked() and true or false end)

    local name = panel:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    name:SetPoint("TOPLEFT", x.name, y - 4)
    name:SetText(HEADING[kind])

    local emoteText = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    emoteText:SetPoint("TOPLEFT", x.label, y - 5)
    emoteText:SetText("Emote")
    row.emote = CreateFrame("Button", nil, panel, "UIPanelButtonTemplate")
    row.emote:SetPoint("TOPLEFT", x.drop, y)
    row.emote:SetSize(144, 22)
    row.emote:SetScript("OnClick", function() openMenu(kind) end)
    local arrow = row.emote:CreateTexture(nil, "OVERLAY")
    arrow:SetSize(14, 14)
    arrow:SetPoint("RIGHT", -3, 0)
    arrow:SetTexture(ARROW_DOWN)
    arrow:SetTexCoord(0.2, 0.8, 0.2, 0.8)

    row.whisper = CreateFrame("CheckButton", nil, panel, "UICheckButtonTemplate")
    row.whisper:SetPoint("TOPLEFT", x.whisper, y - LINE + 4)
    row.whisper:SetSize(26, 26)
    row.whisper:SetScript("OnClick", function(self) db[kind].whisper = self:GetChecked() and true or false end)
    local whisperText = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    whisperText:SetPoint("TOPLEFT", x.said, y - LINE - 4)
    whisperText:SetText("Whisper")

    row.message = CreateFrame("EditBox", nil, panel, "InputBoxTemplate")
    row.message:SetPoint("TOPLEFT", x.box, y - LINE)
    row.message:SetSize(420, 22)
    row.message:SetAutoFocus(false)
    row.message:SetMaxLetters(MAX_MESSAGE)
    row.message:SetScript("OnTextChanged", function(self, userInput)
      if userInput then db[kind].message = self:GetText() end
    end)
    row.message:SetScript("OnEnterPressed", function(self) self:ClearFocus() end)
    row.message:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)

    panel.rows[kind] = row
  end

  -- "Thank the same player ... at most once every [5] minutes."
  local below = TOP - #KINDS * KIND_HEIGHT - 6
  local before = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  before:SetPoint("TOPLEFT", 16, below - 4)
  before:SetText("For buffs and trades, thank the same player at most once every")
  panel.every = CreateFrame("EditBox", nil, panel, "InputBoxTemplate")
  panel.every:SetPoint("LEFT", before, "RIGHT", 10, 0)
  panel.every:SetSize(30, 22)
  panel.every:SetAutoFocus(false)
  panel.every:SetNumeric(true)
  panel.every:SetMaxLetters(3)
  panel.every:SetScript("OnTextChanged", function(self, userInput)
    local n = userInput and tonumber(self:GetText())
    if n then db.every = math.max(0, math.min(MAX_EVERY, math.floor(n))) end
  end)
  panel.every:SetScript("OnEditFocusLost", function(self) self:SetText(tostring(db.every)) end)
  panel.every:SetScript("OnEnterPressed", function(self) self:ClearFocus() end)
  panel.every:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  local after = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  after:SetPoint("LEFT", panel.every, "RIGHT", 6, 0)
  after:SetText("minutes (0 to 60)")

  local note = panel:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  note:SetPoint("TOPLEFT", 16, below - 32)
  note:SetWidth(WIDTH)
  note:SetJustifyH("LEFT")
  if onForever then
    note:SetText("An emote is aimed at the player by name, as if you typed /thank and their name, so they have to be nearby.\n"
                 .. "This game is surest of who cast a buff when it has them as your target, under your mouse or by nameplate, so friendly nameplates help.\n"
                 .. "A trade is thanked for when the other player gave you something: an item, gold, an enchant or a picked lock.")
  else
    note:SetText("An emote is aimed at the player, as if you typed /thank and their name, so they have to be nearby.\n"
                 .. "A trade is thanked for when the other player gave you something: an item, gold, an enchant or a picked lock.")
  end

  -- Debug has a box of its own under the note: ticking it does what
  -- /hattip debug does.
  panel.debug = CreateFrame("CheckButton", nil, panel, "UICheckButtonTemplate")
  panel.debug:SetPoint("TOPLEFT", note, "BOTTOMLEFT", 0, -10)
  panel.debug:SetScript("OnClick", function(self) switchDebug(self:GetChecked()) end)
  local debugLabel = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
  debugLabel:SetPoint("LEFT", panel.debug, "RIGHT", 2, 0)
  debugLabel:SetText("Debug messages")
  local debugNote = panel:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  debugNote:SetPoint("TOPLEFT", panel.debug, "BOTTOMLEFT", 30, 0)
  debugNote:SetWidth(WIDTH - 30)
  debugNote:SetJustifyH("LEFT")
  debugNote:SetText("Print each buff, resurrection, summon and trade as it's noticed, and what Hattip does about it, "
                    .. "in grey, in your chat window. Same as /hattip debug. Stays on until you switch it off.")

  buildMenu()
  panel:SetScript("OnShow", refreshPanel)
  panel:SetScript("OnHide", closeMenu)

  if Settings and Settings.RegisterCanvasLayoutCategory then
    category = Settings.RegisterCanvasLayoutCategory(panel, "Hattip")
    Settings.RegisterAddOnCategory(category)
  end
end

---------------------------------------------------------------------------
-- Commands
---------------------------------------------------------------------------
local HELP = {
  "/hattip  -  open the settings",
  "/hattip test  -  show what each kind of thanks would do, without sending anything",
  "/hattip debug  -  print each buff, resurrection, summon and trade as it's noticed",
}

-- What a kind of thanks would do for a player called name.
local function describe(kind, name)
  local cfg = db[kind]
  if not cfg.on then return HEADING[kind] .. ": off" end
  local parts = {}
  if cfg.emote ~= "" then
    parts[#parts + 1] = format("/%s %s", cfg.emote:lower(), name)
  end
  if cfg.whisper then
    local msg = fill(cfg.message, name, kind == "buff" and "Power Word: Fortitude" or WHAT[kind])
    if strtrim(msg) ~= "" then parts[#parts + 1] = format("whisper \"%s\"", msg) end
  end
  if #parts == 0 then return HEADING[kind] .. ": on, but nothing to do" end
  return HEADING[kind] .. ": " .. table.concat(parts, ", then ")
end

local function test()
  for _, kind in ipairs(KINDS) do say("%s", describe(kind, "Bob")) end
end

-- Open the settings window at our page. The game blocks addons from opening
-- it during combat (and blames the addon), so in a fight it waits and opens
-- when the fight ends.
local settingsWaiting = false

local function openSettings()
  if not category then
    say("the settings window isn't available here.")
  elseif InCombatLockdown() then
    settingsWaiting = true
    say("the settings can't be opened in a fight. They'll open when it ends.")
  else
    settingsWaiting = false
    pcall(Settings.OpenToCategory, category:GetID())
  end
end

local function fightEnded()
  if settingsWaiting then openSettings() end
end

-- Debug is saved for the account: it stays on over a /reload, so it can show
-- what happens while the addon loads, until it is switched off again.
function switchDebug(on)
  debugging = on and true or false
  db.debug = debugging
  if panel then panel.debug:SetChecked(debugging) end
  say("debug %s.", debugging and "on" or "off")
  if not debugging then return end
  if getCombatLog then
    say("Buffs are read from the combat log: anyone who buffs you can be thanked.")
  else
    say("This game has no combat log for addons. Who cast a buff comes from your target, your mouse pointer or a nameplate, and failing those from the buff itself.")
  end
  say("Emotes: %s. The line the game shows for each one is printed here.", onForever and "the real emote, aimed at the player by name"
    or "the real emote, aimed through the player's nameplate, your group or your mouse pointer when the game has them there, otherwise by name")
end

SLASH_HATTIP1 = "/hattip"
SlashCmdList.HATTIP = function(msg)
  if not (db and panel) then
    say("didn't finish loading. Try /reload, and check for errors.")
    return
  end
  local word = strtrim(msg or ""):match("^(%S*)"):lower()
  if word == "" then
    openSettings()
  elseif word == "test" then
    test()
  elseif word == "debug" then
    switchDebug(not debugging)
  elseif word == "help" then
    for _, line in ipairs(HELP) do say("%s", line) end
  else
    say("no command called %s. Type /hattip help for commands.", word)
  end
end

---------------------------------------------------------------------------
-- Startup
---------------------------------------------------------------------------
local function hookFunctions()
  local function hook(t, name, fn)
    if type(t) == "table" and type(t[name]) == "function" then hooksecurefunc(t, name, fn) end
  end
  hook(_G, "AcceptResurrect", function() pcall(accepted, "res") end)
  hook(C_SummonInfo, "ConfirmSummon", function() pcall(accepted, "summon") end)
end

local HANDLERS = {
  RESURRECT_REQUEST = function(inviter) offered("res", inviter) end,
  CONFIRM_SUMMON = function()
    offered("summon", C_SummonInfo and C_SummonInfo.GetSummonConfirmSummoner and C_SummonInfo.GetSummonConfirmSummoner())
  end,
  TRADE_SHOW = function() trade = {} readTrade() end,
  TRADE_PLAYER_ITEM_CHANGED = readTrade,
  TRADE_TARGET_ITEM_CHANGED = readTrade,
  TRADE_MONEY_CHANGED = readTrade,
  TRADE_ACCEPT_UPDATE = onAcceptUpdate,
  TRADE_CLOSED = function() if trade and not trade.closed then trade.closed = GetTime() end end,
  UI_INFO_MESSAGE = function(_, msg)
    if trade and ERR_TRADE_COMPLETE and text(msg) == ERR_TRADE_COMPLETE then finishTrade() end
  end,
  LOADING_SCREEN_ENABLED = function() loadingSince = GetTime() end,
  LOADING_SCREEN_DISABLED = loadingEnded,
  PLAYER_REGEN_ENABLED = fightEnded,
  CHAT_MSG_TEXT_EMOTE = emoteShown,
}
-- Who cast a buff: the combat log where addons can read it (Classic Era),
-- otherwise the list of your own buffs as it changes (Forever).
if getCombatLog then
  HANDLERS.COMBAT_LOG_EVENT_UNFILTERED = onCombatLog
else
  HANDLERS.UNIT_AURA = onAuras
end

local events = CreateFrame("Frame")
pcall(events.RegisterEvent, events, "ADDON_LOADED")
pcall(events.RegisterEvent, events, "PLAYER_LOGIN")
for e in pairs(HANDLERS) do pcall(events.RegisterEvent, events, e) end

events:SetScript("OnEvent", function(_, event, ...)
  if event == "ADDON_LOADED" then
    if ... == ADDON then loadSettings() end
  elseif event == "PLAYER_LOGIN" then
    if not db then return end
    myGUID = text(UnitGUID("player"))
    buildPanel()
    hookFunctions()
    if debugging then say("debug is on. /hattip debug or the settings page switches it off.") end
  elseif event == "LOADING_SCREEN_ENABLED" or event == "LOADING_SCREEN_DISABLED" then
    -- Kept track of from the start: the loading screen of signing in can
    -- come down before PLAYER_LOGIN.
    pcall(HANDLERS[event])
  elseif db and panel then
    -- Unit checks can return hidden values on Forever, which error when
    -- tested, so each handler runs under pcall: a hidden value is skipped.
    local ok, err = pcall(HANDLERS[event], ...)
    if not ok then dbg("%s: %s", event, tostring(err)) end
  end
end)

-- Huzzah: emotes and sends a message when someone levels up. Group members,
-- guildmates, strangers nearby and your own level-ups each have their own
-- settings, in Options > AddOns > Huzzah.
local ADDON = ...

local db              -- HuzzahDB: settings for each kind of level-up
local category        -- our page in the game's settings window
local debugging = false
local switchDebug     -- switches debug on or off, from /huzzah debug or the settings page

local function say(fmt, ...) print("|cffffd100Huzzah|r: " .. format(fmt, ...)) end
local function dbg(fmt, ...) if debugging then say("|cff999999" .. fmt .. "|r", ...) end end

-- Forever hides some values from addons at restricted moments ("secret
-- values"). They can't be compared or used as keys, so anything that might
-- be one is checked first. Classic Era has no issecretvalue.
local function isSecret(v) return issecretvalue ~= nil and issecretvalue(v) end

---------------------------------------------------------------------------
-- Settings
---------------------------------------------------------------------------
local KINDS = { "group", "guild", "stranger", "self" }
-- list is the name of a Hawker preset to take the message from, "" for none.
local DEFAULTS = {
  group    = { on = true,  emote = "CHEER",        message = "Gz {name}, {level}!",       list = "" },
  guild    = { on = true,  emote = "CONGRATULATE", message = "Grats on {level}, {name}!", list = "" },
  stranger = { on = false, emote = "APPLAUD",      message = "Gz on {level}!",            list = "" },
  self     = { on = false, emote = "FLEX",         message = "Ding {level}!",             list = "" },
}
local HEADING = { group = "Group", guild = "Guild", stranger = "Strangers", self = "You" }
local ROW_LABEL = { group = "Group member", guild = "Guildmate", stranger = "Stranger", self = "You" }
local SENT_TO = { group = "Party / raid", guild = "Guild", stranger = "Whisper", self = "Guild" }
-- The same, as the settings page says it beside each kind.
local SENT_NOTE = { group = "to party or raid chat", guild = "to guild chat", stranger = "as a whisper", self = "to guild chat" }

-- Emotes to pick from, in order: token, label, and the custom emote line
-- used when the player isn't your target. "" is no emote.
local EMOTES = {
  { "", "None" },
  { "APPLAUD", "Applaud", "applauds %s." },
  { "BOW", "Bow", "bows to %s." },
  { "CHEER", "Cheer", "cheers for %s!" },
  { "CLAP", "Clap", "claps for %s." },
  { "CONGRATULATE", "Congratulate", "congratulates %s!" },
  { "DANCE", "Dance", "dances for %s!" },
  { "FLEX", "Flex", "flexes at %s." },
  { "GRIN", "Grin", "grins at %s." },
  { "HUG", "Hug", "hugs %s." },
  { "ROAR", "Roar", "roars for %s!" },
  { "SALUTE", "Salute", "salutes %s." },
  { "WAVE", "Wave", "waves at %s." },
}

local function loadSettings()
  HuzzahDB = HuzzahDB or {}
  db = HuzzahDB
  for _, kind in ipairs(KINDS) do
    if type(db[kind]) ~= "table" then db[kind] = {} end
    for k, v in pairs(DEFAULTS[kind]) do
      if db[kind][k] == nil then db[kind][k] = v end
    end
    if type(db[kind].list) ~= "string" then db[kind].list = "" end
  end
  db.debug = db.debug == true   -- saved, so it is still on after a /reload
  debugging = db.debug
end

---------------------------------------------------------------------------
-- Reacting
--
-- Each level-up gets one reaction, a moment later so it doesn't look
-- instant. A player seen dinging through several units (party1 and target,
-- or the guild list) is still congratulated once per level.
---------------------------------------------------------------------------
local DELAY_MIN, DELAY_MAX = 1, 3  -- seconds before reacting
local MAX_CHAT = 255               -- the game's limit for one chat line

local myRealm
-- Who has been cheered for a level: "<character ID>:level" and
-- "Name-Realm:level" -> true. The ID is what counts when the game gives one:
-- the same player's name is written differently from place to place.
local reacted = {}

-- "Name-Realm" for the player under unit, or nil. On Forever the second
-- value of UnitName is the surname, so there this is "First-Surname", while
-- the guild list writes the same player "First Surname".
local function fullName(unit)
  local name, realm = UnitName(unit)
  if isSecret(name) or isSecret(realm) or type(name) ~= "string" or name == "" then return end
  if type(realm) ~= "string" or realm == "" then realm = myRealm end
  return name .. "-" .. realm
end

-- The character ID of the player under unit, or nil when the game won't say.
local function idOf(unit)
  local ok, id = pcall(UnitGUID, unit)
  if ok and not isSecret(id) and type(id) == "string" and id ~= "" then return id end
end

-- The name to call a player in a message: the first name, without realm or surname.
local function firstName(full)
  local short = Ambiguate(full, "short")
  return short:match("^[^%s%-]+") or short
end

local function fill(message, name, level)
  local text = message:gsub("{name}", function() return name end)
  text = text:gsub("{level}", function() return tostring(level) end)
  return text
end

-- Hawker, when it's installed, keeps named lists of lines. HawkerPick(name)
-- hands over a random line as it was typed, or nil and why; Huzzah fills in
-- the name and level and does the sending.
local function hawkerLine(list)
  if type(HawkerPick) ~= "function" then return nil, "Hawker isn't loaded" end
  local ok, line, why = pcall(HawkerPick, list)
  if not ok then return nil, "Hawker gave an error" end
  if type(line) ~= "string" or strtrim(line) == "" then
    return nil, type(why) == "string" and why or "it gave no line"
  end
  return line
end

-- What to say for a level-up: a random line from the row's Hawker list when
-- one is picked and can be used, otherwise the typed message. Also returns
-- the list the line came from, or nil and why the list wasn't used.
local function wording(cfg, name, level)
  local typed = fill(cfg.message, name, level)
  if cfg.list == "" then return typed end
  local line, why = hawkerLine(cfg.list)
  if line then
    local text = fill(line, name, level)
    if #text <= MAX_CHAT then return text, cfg.list end
    why = "its line is too long for chat"
  end
  return typed, nil, why
end

local function channelFor(kind, target)
  if kind == "group" then
    if IsInRaid() then return "RAID" elseif IsInGroup() then return "PARTY" end
  elseif kind == "guild" or kind == "self" then
    if IsInGuild() then return "GUILD" end
  elseif kind == "stranger" then
    return "WHISPER", target
  end
end

local function chatLocked()
  return C_ChatInfo ~= nil and C_ChatInfo.InChatMessagingLockdown ~= nil and C_ChatInfo.InChatMessagingLockdown()
end

local function sendChat(text, channel, to)
  local send = (C_ChatInfo and C_ChatInfo.SendChatMessage) or SendChatMessage
  return send ~= nil and (pcall(send, text, channel, nil, to))
end

-- A message that can't go out now (chat is locked during a boss fight, or
-- the game refuses it) is tried again a few times. attempt() returns true
-- when it's dealt with, or false and why when it should be tried again.
local RETRY_EVERY, RETRIES = 5, 3  -- seconds between tries, tries after the first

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

-- The custom emote line for token, naming the player: "cheers for Bob!".
local function emoteLine(token, name)
  for _, e in ipairs(EMOTES) do
    if e[1] == token and e[3] then return format(e[3], name) end
  end
  return format("%ss at %s.", token:lower(), name)
end

-- Is this player the one you have targeted? By character ID when both are known.
local function isTarget(full, guid)
  local id = guid and idOf("target")
  if id then return id == guid end
  local ok, name = pcall(fullName, "target")
  return ok and name == full
end

-- Forever blocks emote lines that aren't sent from a key press, and ours come
-- from a timer. A blocked call does nothing and raises no error, so it can't
-- be caught: on Forever the line isn't tried at all.
local emoteLinesBlocked = (select(4, GetBuildInfo()) or 0) >= 16000

-- The game aims an emote only at your current target; a name given with it
-- is ignored. So the player who dinged gets the real emote if they're your
-- target, and otherwise a custom emote line naming them. A plain emote never
-- plays while someone else (or nobody) is targeted: it would cheer at them.
local function emoteAt(kind, token, full, short, guid)
  local emote = (C_ChatInfo and C_ChatInfo.PerformEmote) or DoEmote
  if kind ~= "self" and not isTarget(full, guid) then
    if emoteLinesBlocked then
      dbg("no emote: %s is not your target (Forever blocks emote lines)", short)
      return
    end
    local line = emoteLine(token, short)
    if not chatLocked() and sendChat(line, "EMOTE") then
      dbg("custom emote: %s", line)
    else
      dbg("couldn't send the custom emote, and %s is not your target: no emote", short)
    end
    return
  end
  if emoteLinesBlocked then dbg("plain emote /%s at your target", token:lower()) end
  if emote then pcall(emote, token) end
end

local function perform(kind, full, level, guid)
  local cfg = db[kind]
  if not cfg.on then return end
  local short, target = firstName(full), Ambiguate(full, "none")

  if cfg.emote ~= "" then emoteAt(kind, cfg.emote, full, short, guid) end

  local text, from, why = wording(cfg, short, level)
  if from then
    dbg("line from Hawker's %s list: %s", from, text)
  elseif why then
    dbg("Hawker's %s list not used (%s): your typed message instead", cfg.list, why)
  end
  if strtrim(text) == "" then return end
  if #text > MAX_CHAT then
    dbg("message for %s is too long for chat, not sent", short)
    return
  end
  deliver("message for " .. short, function()
    -- Looked up at each try: the group or guild may be gone by then.
    local channel, to = channelFor(kind, target)
    if not channel then return true end
    if chatLocked() then return false, "chat is locked" end
    if not sendChat(text, channel, to) then return false, "the game refused it" end
    return true
  end)
end

local myName, myGUID  -- your name and character ID, remembered while the game shows them
local SELF_WINDOW = 30   -- seconds after your own ding when nobody is cheered for that level
local ownDing            -- { level, at } of your last level-up

-- Is full ("Name-Realm") you? Only the name part is compared, ignoring case:
-- the guild list can write the realm differently, and Forever can hide your
-- name at restricted moments, when the one remembered is used.
local function rememberMe()
  local name = UnitName("player")
  if not isSecret(name) and type(name) == "string" and name ~= "" then myName = name end
  local guid = UnitGUID and UnitGUID("player")
  if not isSecret(guid) and type(guid) == "string" and guid ~= "" then myGUID = guid end
end

local function isMe(full)
  rememberMe()
  return myName ~= nil and full:match("^[^-]+"):lower() == myName:lower()
end

-- Is this guild list entry you? Its character ID says so for certain; the
-- name is the fallback when the list doesn't give one.
local function isMeEntry(m)
  rememberMe()
  if m.guid and myGUID then return m.guid == myGUID end
  return isMe(m.name)
end

-- Did you reach this level yourself a moment ago? Then a guild list or unit
-- change to that level is most likely you under a name Huzzah didn't match.
local function justReached(level)
  return ownDing ~= nil and ownDing.level == level and GetTime() - ownDing.at <= SELF_WINDOW
end

-- source says where the ding was seen, for /huzzah debug. notMe is true when
-- the player's character ID has already shown it isn't you. guid is their
-- character ID when it's known: one level-up then gets one reaction, however
-- the name was written where it was seen.
local function react(kind, full, level, source, notMe, guid)
  if kind ~= "self" and not notMe and isMe(full) then return end  -- your own ding is "self" only
  local byName, byID = full .. ":" .. level, guid and (guid .. ":" .. level)
  if reacted[byName] or (byID and reacted[byID]) then return end
  reacted[byName] = true
  if byID then reacted[byID] = true end
  dbg("%s reached level %d (%s, from %s)", full, level, kind, source)
  if not db[kind].on then return end
  -- Checked when the reaction is due: your own PLAYER_LEVEL_UP can come
  -- just after the guild list shows your new level.
  local function skip()
    if kind ~= "self" and not notMe and justReached(level) then
      dbg("not cheering %s: you just reached level %d yourself, so it may be you", full, level)
      return true
    end
  end
  if skip() then return end
  C_Timer.After(DELAY_MIN + math.random() * (DELAY_MAX - DELAY_MIN), function()
    if not skip() then perform(kind, full, level, guid) end
  end)
end

---------------------------------------------------------------------------
-- Seeing level-ups
--
-- The game only reports another player's level change (UNIT_LEVEL) for units
-- it tracks: group members, target, mouseover, focus and nameplates. Levels
-- are remembered when those units appear, so a change can be told from a
-- first look. Guildmates elsewhere are found by comparing the guild list
-- each time it refreshes.
---------------------------------------------------------------------------
local ROSTER_EVERY = 30  -- seconds between guild list refreshes

local SETTLE = 5         -- seconds after a member's level is first read in the group when changes aren't dings

local levels = {}        -- "Name-Realm" -> last level seen
-- Members of your group: "Name-Realm" -> when their level was first read in
-- the group, or false while the game hasn't shown it yet. The level
-- remembered from before someone joined says nothing about a ding: they may
-- have gained levels elsewhere. So a member's first reading in the group is
-- only noted, and so is a change just after it (a guess: the game can show
-- an older level for a moment after someone joins).
local grouped = {}

-- Name of another player under unit, their level when the game shows it,
-- and their character ID when it does.
local function playerAt(unit)
  if not UnitIsPlayer(unit) then return end
  local me = UnitIsUnit(unit, "player")
  if isSecret(me) or me then return end  -- hidden: it might be you
  local full = fullName(unit)
  if not full then return end
  local guid = idOf(unit)
  rememberMe()
  if guid and guid == myGUID then return end  -- you, whatever UnitIsUnit said
  local level = UnitLevel(unit)
  if isSecret(level) or type(level) ~= "number" or level <= 0 then level = nil end
  return full, level, guid
end

local function remember(unit)
  local full, level = playerAt(unit)
  if full and level then levels[full] = level end
end

local function rememberGroup()
  local here = {}
  local function look(unit)
    local full, level = playerAt(unit)
    if not full then return end
    here[full] = true
    if grouped[full] then
      if level then levels[full] = level end
    elseif level then
      levels[full], grouped[full] = level, GetTime()
      dbg("%s joined your group at level %d: noted, no cheer", full, level)
    else
      grouped[full] = false
    end
  end
  -- Each unit on its own: one hidden value mustn't stop the rest being read.
  for i = 1, 4 do pcall(look, "party" .. i) end
  for i = 1, 40 do pcall(look, "raid" .. i) end
  for full in pairs(grouped) do
    if not here[full] then grouped[full] = nil end
  end
end

local function kindOf(unit)
  if UnitInParty(unit) or UnitInRaid(unit) then return "group" end
  if UnitIsInMyGuild and UnitIsInMyGuild(unit) then return "guild" end
  return "stranger"
end

local function onUnitLevel(unit)
  if type(unit) ~= "string" or unit == "player" then return end
  local full, level, guid = playerAt(unit)
  if not (full and level) then return end
  local old, kind = levels[full], kindOf(unit)
  levels[full] = level
  if kind == "group" then
    local since = grouped[full]
    if not since then
      grouped[full] = GetTime()
      dbg("%s joined your group at level %d: noted, no cheer", full, level)
      return
    elseif GetTime() - since < SETTLE then
      if old ~= level then dbg("%s is level %d just after joining: noted, no cheer", full, level) end
      return
    end
  end
  -- With both character IDs known the game has shown it isn't you: a player
  -- who shares your first name is cheered like anyone else.
  if old and level > old then react(kind, full, level, unit, guid ~= nil and myGUID ~= nil, guid) end
end

-- Each readable guild list entry: name ("Name-Realm"), level, online and
-- guid (character ID, when the list gives one). Also returns how many
-- entries there were, and how many of those the game hid.
local function guildList()
  local list, total, hidden = {}, GetNumGuildMembers() or 0, 0
  if isSecret(total) or type(total) ~= "number" then return list, 0, 0 end
  for i = 1, total do
    local name, _, _, level, _, _, _, _, online, _, _, _, _, _, _, _, guid = GetGuildRosterInfo(i)
    if not isSecret(name) and type(name) == "string" and not isSecret(level) and type(level) == "number" then
      if not name:find("-", 1, true) then name = name .. "-" .. myRealm end
      if isSecret(guid) or type(guid) ~= "string" or guid == "" then guid = nil end
      list[#list + 1] = { name = name, level = level, online = online, guid = guid }
    else
      hidden = hidden + 1
    end
  end
  return list, total, hidden
end

-- Names on the guild list at the last look. Someone new to the list (they
-- joined, or rejoined after levelling elsewhere) is only noted.
local listed = {}

local function scanGuild()
  if not IsInGuild() then
    listed = {}
    return
  end
  local members, total, hidden = guildList()
  local seen = {}
  for _, m in ipairs(members) do
    if not isMeEntry(m) then  -- you're on the list too; your own ding is "self"
      seen[m.name] = true
      local old = listed[m.name] and levels[m.name]
      levels[m.name] = m.level
      if old and m.level > old and m.online then react("guild", m.name, m.level, "the guild list", nil, m.guid) end
    end
  end
  -- A list the game gave empty or partly hidden doesn't say who left.
  if total > 0 and hidden == 0 then
    listed = seen
  else
    for name in pairs(seen) do listed[name] = true end
  end
end

local function askForRoster()
  if IsInGuild() then
    local ask = (C_GuildInfo and C_GuildInfo.GuildRoster) or GuildRoster
    if ask then ask() end
  end
end

local function rosterLoop()
  askForRoster()
  C_Timer.After(ROSTER_EVERY, rosterLoop)
end

---------------------------------------------------------------------------
-- The hidden message
--
-- Your own level-up is told to the guild and the group by an addon message,
-- which only other players' Huzzah sees: "1;ding;<your character ID>;<level>".
-- It goes out whether or not the "You" line is switched on, so they can
-- cheer at once instead of waiting to notice. Players without Huzzah are
-- still noticed the usual way.
---------------------------------------------------------------------------
local PREFIX, VERSION = "Huzzah", "1"
local prefixReady = false

local function registerPrefix()
  local register = (C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix) or RegisterAddonMessagePrefix
  prefixReady = register ~= nil and (pcall(register, PREFIX)) or false
end

local ROUTES = {
  { name = "the guild", channel = function() return IsInGuild() and "GUILD" or nil end },
  { name = "the group", channel = function() return channelFor("group") end },
}

local function tellDing(level)
  rememberMe()
  local send = (C_ChatInfo and C_ChatInfo.SendAddonMessage) or SendAddonMessage
  if not (send and prefixReady) then return end
  if not myGUID then
    dbg("the game is hiding your character ID: no hidden message for level %d", level)
    return
  end
  local text = table.concat({ VERSION, "ding", myGUID, tostring(level) }, ";")
  for _, route in ipairs(ROUTES) do
    deliver("hidden message to " .. route.name, function()
      local channel = route.channel()
      if not channel then return true end
      if chatLocked() then return false, "chat is locked" end
      local ok, result = pcall(send, PREFIX, text, channel)
      if not ok then return false, "the game refused it" end
      -- 0 is sent; the old function returns nothing.
      if not isSecret(result) and type(result) == "number" and result ~= 0 then
        return false, "result " .. result
      end
      dbg("told %s you reached level %d (hidden message on %s)", route.name, level, channel)
      return true
    end)
  end
end

-- Who sent it: a group member or a guildmate, found by character ID (names
-- can be written differently, and on Forever with a surname). A guild list
-- entry without an ID is matched by the sender's name. Returns the kind and
-- the name Huzzah knows them by, the same one seen level-ups use.
local function whoSent(guid, sender)
  local found
  local function look(unit)
    local id = UnitGUID(unit)
    if not found and not isSecret(id) and id == guid then found = fullName(unit) end
  end
  for i = 1, 4 do pcall(look, "party" .. i) end
  for i = 1, 40 do pcall(look, "raid" .. i) end
  if found then return "group", found end
  if not IsInGuild() then return end
  if sender and not sender:find("-", 1, true) then sender = sender .. "-" .. myRealm end
  local byName
  for _, m in ipairs(guildList()) do
    if m.guid == guid then return "guild", m.name end
    if not m.guid and m.name == sender then byName = m.name end
  end
  if byName then return "guild", byName end
end

local function onHeard(prefix, text, channel, sender)
  if isSecret(prefix) or prefix ~= PREFIX then return end
  if isSecret(text) or type(text) ~= "string" or isSecret(channel) then return end
  if channel ~= "GUILD" and channel ~= "PARTY" and channel ~= "RAID" then return end
  local version, guid, level = text:match("^(%d+);ding;(Player%-[%w%-]+);(%d+)$")
  level = tonumber(level)
  if version ~= VERSION or not level or level < 2 or level > 999 then return end
  rememberMe()
  if guid == myGUID then return end  -- guild and group messages come back to their sender
  if isSecret(sender) or type(sender) ~= "string" then sender = nil end
  local kind, full = whoSent(guid, sender)
  if not kind then
    dbg("heard a level-up to %d on %s from %s, who isn't in your group or on the guild list: ignored",
      level, channel, sender or "someone")
    return
  end
  if (levels[full] or 0) < level then levels[full] = level end
  react(kind, full, level, "their Huzzah on " .. channel, true, guid)
end

---------------------------------------------------------------------------
-- Settings panel (Options > AddOns > Huzzah)
--
-- Each kind of level-up has a tick box and two dropdowns: Emote, and Say
-- (your own message, or one of Hawker's lists) with the message box beside
-- it. The dropdowns are Huzzah's own frames, because Blizzard's dropdown
-- templates differ between the two games: every dropdown opens the one menu,
-- and a sheet under the menu catches a click anywhere else and closes it.
---------------------------------------------------------------------------
local MAX_MESSAGE = 200  -- letters, leaving room for a name and level
local MENU_ROWS = 20     -- lines the menu shows at once; the wheel reaches the rest
local MENU_WIDTH, MENU_LINE = 170, 18
local OWN = "My own message"
local GOLD, GREY, RED = "|cffffd100", "|cff808080", "|cffff4040"
local ARROW_DOWN = "Interface\\Buttons\\UI-ScrollBar-ScrollDownButton-Up"
local panel

local function emoteIndex(token)
  for i, e in ipairs(EMOTES) do if e[1] == token then return i end end
end

local function emoteLabel(token)
  local i = emoteIndex(token)
  if i then return EMOTES[i][2] end
  return token:sub(1, 1) .. token:sub(2):lower()
end

-- The names of Hawker's lists, or nil when Hawker isn't loaded.
local function hawkerLists()
  if type(HawkerPresets) ~= "function" then return end
  local ok, names = pcall(HawkerPresets)
  if not ok or type(names) ~= "table" then return end
  local lists = {}
  for _, name in ipairs(names) do
    if type(name) == "string" and name ~= "" then lists[#lists + 1] = name end
  end
  return lists
end

-- Where list is among names, whatever its capitals.
local function listIndex(names, list)
  for i, name in ipairs(names) do
    if name:lower() == list:lower() then return i end
  end
end

local function showEmote(kind)
  panel.rows[kind].emote:SetText(emoteLabel(db[kind].emote))
end

-- The Say dropdown and the message box beside it. While a list of Hawker's
-- is in use the box is greyed out and takes no typing; it still shows the
-- typed message, which is sent if the list is later empty or gone. A picked
-- list that can't be found is shown as missing, and the box stays live:
-- then the typed message is what goes out.
local function showSay(kind)
  local row, list, names = panel.rows[kind], db[kind].list, hawkerLists()
  local i = list ~= "" and names and listIndex(names, list)
  if list == "" then
    row.list:SetText(OWN)
  elseif i then
    row.list:SetText(names[i])
  else
    row.list:SetText(RED .. list .. " (missing)|r")
  end
  local typed = not i
  row.message:SetEnabled(typed)
  if typed then
    row.message:SetTextColor(1, 1, 1)
  else
    row.message:ClearFocus()
    row.message:SetTextColor(0.5, 0.5, 0.5)
  end
end

-- What a dropdown offers, top to bottom: { label, value } for a choice, and
-- { label } alone for a grey line that can't be picked. which is the setting
-- the dropdown changes: "emote" or "list".
local function menuOptions(which)
  local options = {}
  if which == "emote" then
    for i, e in ipairs(EMOTES) do options[i] = { e[2], e[1] } end
    return options
  end
  options[1] = { OWN, "" }
  local names = hawkerLists()
  if not names then
    options[2] = { "Hawker isn't installed" }
  elseif #names == 0 then
    options[2] = { "Hawker has no lists" }
  else
    options[2] = { "Hawker lists" }
    for _, name in ipairs(names) do options[#options + 1] = { name, name } end
  end
  return options
end

local function closeMenu()
  panel.menu:Hide()
  panel.catcher:Hide()
end

local function drawMenu()
  local menu = panel.menu
  local options, current = menu.options, db[menu.kind][menu.which]
  menu.offset = math.max(0, math.min(menu.offset, #options - MENU_ROWS))
  local shown = 0
  for i, item in ipairs(menu.items) do
    local option = options[menu.offset + i]
    item.option = option or false
    if option then
      shown = shown + 1
      local label, value = option[1], option[2]
      if value == nil then
        item:SetText(GREY .. label .. "|r")
      elseif value:lower() == current:lower() then
        item:SetText(GOLD .. label .. "|r")
      else
        item:SetText(label)
      end
      item:SetEnabled(value ~= nil)
      item:Show()
    else
      item:Hide()
    end
  end
  menu:SetSize(MENU_WIDTH, shown * MENU_LINE + 8)
end

-- Open a dropdown's menu under it, or close it if it's the one that's open.
local function openMenu(which, kind)
  local menu = panel.menu
  if menu:IsShown() and menu.which == which and menu.kind == kind then
    closeMenu()
    return
  end
  menu.which, menu.kind, menu.offset = which, kind, 0
  menu.options = menuOptions(which)
  drawMenu()
  menu:ClearAllPoints()
  menu:SetPoint("TOPLEFT", panel.rows[kind][which], "BOTTOMLEFT", 0, -2)
  panel.catcher:Show()
  menu:Show()
end

local function pickFromMenu(option)
  local menu = panel.menu
  if not option or option[2] == nil then return end
  db[menu.kind][menu.which] = option[2]
  closeMenu()
  if menu.which == "emote" then showEmote(menu.kind) else showSay(menu.kind) end
end

local function refreshPanel()
  for _, kind in ipairs(KINDS) do
    local row, cfg = panel.rows[kind], db[kind]
    row.check:SetChecked(cfg.on)
    row.message:SetText(cfg.message)
    showEmote(kind)
    showSay(kind)
  end
  panel.debug:SetChecked(debugging)
end

-- A button that opens the menu: what's picked, and an arrow at its right.
local function dropdown(which, kind, x, y, width)
  local b = CreateFrame("Button", nil, panel, "UIPanelButtonTemplate")
  b:SetPoint("TOPLEFT", x, y)
  b:SetSize(width, 22)
  b:SetScript("OnClick", function() openMenu(which, kind) end)
  local arrow = b:CreateTexture(nil, "OVERLAY")
  arrow:SetSize(14, 14)
  arrow:SetPoint("RIGHT", -3, 0)
  arrow:SetTexture(ARROW_DOWN)
  arrow:SetTexCoord(0.2, 0.8, 0.2, 0.8)
  -- A long list name is cut short instead of running over the arrow.
  local text = b:GetFontString()
  if type(text) == "table" then
    text:ClearAllPoints()
    text:SetPoint("LEFT", 8, 0)
    text:SetPoint("RIGHT", -18, 0)
    text:SetJustifyH("LEFT")
    text:SetWordWrap(false)
  end
  return b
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
  menu:Hide()
  local edge = menu:CreateTexture(nil, "BACKGROUND")
  edge:SetAllPoints()
  edge:SetColorTexture(0.6, 0.5, 0.2, 1)
  local back = menu:CreateTexture(nil, "BORDER")
  back:SetPoint("TOPLEFT", 1, -1)
  back:SetPoint("BOTTOMRIGHT", -1, 1)
  back:SetColorTexture(0.05, 0.05, 0.05, 1)
  menu.which, menu.kind, menu.offset, menu.options = "emote", KINDS[1], 0, {}
  menu.items = {}
  for i = 1, MENU_ROWS do
    local item = CreateFrame("Button", nil, menu)
    item:SetSize(MENU_WIDTH - 8, MENU_LINE)
    item:SetPoint("TOPLEFT", 4, -4 - (i - 1) * MENU_LINE)
    item:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
    item:SetNormalFontObject("GameFontHighlightSmall")
    item:SetText(" ")
    local text = item:GetFontString()
    if type(text) == "table" then
      text:ClearAllPoints()
      text:SetPoint("LEFT", 6, 0)
      text:SetPoint("RIGHT", -6, 0)
      text:SetJustifyH("LEFT")
      text:SetWordWrap(false)
    end
    item.option = false
    item:SetScript("OnClick", function(self) pickFromMenu(self.option) end)
    menu.items[i] = item
  end
  -- More choices than lines: the wheel moves through them.
  menu:EnableMouseWheel(true)
  menu:SetScript("OnMouseWheel", function(_, delta)
    menu.offset = menu.offset - delta
    drawMenu()
  end)
  panel.menu = menu
end

local function buildPanel()
  panel = CreateFrame("Frame", "HuzzahPanel")
  panel.rows = {}

  local WIDTH = 600  -- what the notes wrap to
  local title = panel:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
  title:SetPoint("TOPLEFT", 16, -16)
  title:SetText("Huzzah")
  local intro = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
  intro:SetPoint("TOPLEFT", title, "BOTTOMLEFT", 0, -8)
  intro:SetWidth(WIDTH)
  intro:SetJustifyH("LEFT")
  intro:SetText("What to do when someone levels up. Messages can use {name} and {level}. Pick None as the emote, or leave the message empty, to skip it.")

  -- Two lines for each kind: the tick box, its name, the emote and where the
  -- message goes, then what to say under them.
  local x = { check = 16, name = 46, label = 150, drop = 190, after = 342 }
  local TOP, KIND_HEIGHT, LINE = -76, 62, 26
  for i, kind in ipairs(KINDS) do
    local y = TOP - (i - 1) * KIND_HEIGHT
    local row = {}

    row.check = CreateFrame("CheckButton", nil, panel, "UICheckButtonTemplate")
    row.check:SetPoint("TOPLEFT", x.check, y + 4)
    row.check:SetScript("OnClick", function(self) db[kind].on = self:GetChecked() and true or false end)

    local name = panel:CreateFontString(nil, "ARTWORK", "GameFontNormal")
    name:SetPoint("TOPLEFT", x.name, y - 4)
    name:SetText(ROW_LABEL[kind])

    local emoteLabelText = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    emoteLabelText:SetPoint("TOPLEFT", x.label, y - 5)
    emoteLabelText:SetText("Emote")
    row.emote = dropdown("emote", kind, x.drop, y, 144)

    local sent = panel:CreateFontString(nil, "ARTWORK", "GameFontDisable")
    sent:SetPoint("TOPLEFT", x.after, y - 4)
    sent:SetText(SENT_NOTE[kind])

    local sayLabel = panel:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    sayLabel:SetPoint("TOPLEFT", x.label, y - LINE - 5)
    sayLabel:SetText("Say")
    row.list = dropdown("list", kind, x.drop, y - LINE, 144)

    row.message = CreateFrame("EditBox", nil, panel, "InputBoxTemplate")
    row.message:SetPoint("TOPLEFT", x.after + 6, y - LINE)
    row.message:SetSize(270, 22)
    row.message:SetAutoFocus(false)
    row.message:SetMaxLetters(MAX_MESSAGE)
    row.message:SetScript("OnTextChanged", function(self, userInput)
      if userInput then db[kind].message = self:GetText() end
    end)
    row.message:SetScript("OnEnterPressed", function(self) self:ClearFocus() end)
    row.message:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)

    panel.rows[kind] = row
  end

  local note = panel:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
  note:SetPoint("TOPLEFT", 16, TOP - #KINDS * KIND_HEIGHT - 4)
  note:SetWidth(WIDTH)
  note:SetJustifyH("LEFT")
  note:SetText("With the Hawker addon, Say can be one of its lists: a random line from it is sent. Your own message is greyed out then, and kept as the backup for a list that is empty or gone.\n"
               .. "The game only aims emotes at your target, so anyone else gets a custom emote line naming them, such as \"cheers for Bob!\".\n"
               .. "Guildmates who aren't nearby are noticed when the guild list refreshes, so that reaction can come a minute or so late; those who use Huzzah too are noticed at once.")

  -- Debug has a box of its own under the note: ticking it does what
  -- /huzzah debug does.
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
  debugNote:SetText("Print each level-up as it's noticed, and what Huzzah does about it, in grey, in your chat window. "
                    .. "Same as /huzzah debug. Stays on until you switch it off.")

  buildMenu()
  panel:SetScript("OnShow", refreshPanel)
  panel:SetScript("OnHide", closeMenu)

  if Settings and Settings.RegisterCanvasLayoutCategory then
    category = Settings.RegisterCanvasLayoutCategory(panel, "Huzzah")
    Settings.RegisterAddOnCategory(category)
  end
end

---------------------------------------------------------------------------
-- Commands
---------------------------------------------------------------------------
local HELP = {
  "/huzzah  -  open the settings",
  "/huzzah test  -  show what each kind of level-up would do, without sending anything",
  "/huzzah debug  -  print each level-up as it's noticed",
}

local function describe(kind, name, level)
  local cfg = db[kind]
  if not cfg.on then return HEADING[kind] .. ": off" end
  local parts = {}
  if cfg.emote ~= "" then
    if kind == "self" then
      parts[#parts + 1] = "/" .. cfg.emote:lower()
    elseif emoteLinesBlocked then
      parts[#parts + 1] = format("/%s if %s is your target, otherwise no emote", cfg.emote:lower(), name)
    else
      parts[#parts + 1] = format("/%s if %s is your target, otherwise the emote \"%s %s\"",
        cfg.emote:lower(), name, UnitName("player"), emoteLine(cfg.emote, name))
    end
  end
  local text, from, why = wording(cfg, name, level)
  if from then
    text = format("%s (a line from Hawker's %s list)", text, from)
  elseif why then
    text = format("%s (Hawker's %s list can't be used: %s)", text, cfg.list, why)
  end
  if strtrim(text) ~= "" then parts[#parts + 1] = "to " .. SENT_TO[kind]:lower() .. ": " .. text end
  if #parts == 0 then return HEADING[kind] .. ": on, but nothing to do" end
  return HEADING[kind] .. ": " .. table.concat(parts, ", then ")
end

local function test()
  for _, kind in ipairs(KINDS) do
    if kind == "self" then
      local level = UnitLevel("player")
      say(describe(kind, UnitName("player"), (type(level) == "number" and not isSecret(level) and level or 0) + 1))
    else
      say(describe(kind, "Bob", 20))
    end
  end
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
  local you, listed = fullName("player") or (myName and myName .. " (name hidden right now)") or "hidden", nil
  if IsInGuild() then
    local members, total, hidden = guildList()
    for _, m in ipairs(members) do
      if isMeEntry(m) then listed = m.name .. (m.guid and " (matched by character ID)" or "") end
    end
    if listed then
      say("You are %s; the guild list has you as %s.", you, listed)
    else
      say("You are %s; not on the guild list (it has %d members, %d hidden).", you, total, hidden)
    end
  else
    say("You are %s; not in a guild.", you)
  end
  say("Hidden level-up messages: %s.", prefixReady and "ready" or "not available, the game didn't take the prefix")
  local lists = hawkerLists()
  say("Hawker: %s.", lists and format("loaded, %d list%s", #lists, #lists == 1 and "" or "s") or "not loaded")
end

SLASH_HUZZAH1 = "/huzzah"
SlashCmdList.HUZZAH = function(msg)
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
    for _, line in ipairs(HELP) do say(line) end
  else
    say("no command called %s. Type /huzzah help for commands.", word)
  end
end

---------------------------------------------------------------------------
-- Startup
---------------------------------------------------------------------------
local events = CreateFrame("Frame")
for _, e in ipairs({ "ADDON_LOADED", "PLAYER_LOGIN", "PLAYER_LEVEL_UP", "UNIT_LEVEL",
                     "GROUP_ROSTER_UPDATE", "PLAYER_TARGET_CHANGED", "UPDATE_MOUSEOVER_UNIT",
                     "PLAYER_FOCUS_CHANGED", "NAME_PLATE_UNIT_ADDED", "GUILD_ROSTER_UPDATE",
                     "PLAYER_REGEN_ENABLED", "CHAT_MSG_ADDON" }) do
  pcall(events.RegisterEvent, events, e)
end
events:SetScript("OnEvent", function(_, event, arg1, arg2, arg3, arg4)
  if event == "ADDON_LOADED" then
    if arg1 == ADDON then loadSettings() end
    return
  end
  if not (db and myRealm) and event ~= "PLAYER_LOGIN" then return end
  -- Unit checks can return hidden values on Forever, which error when
  -- tested, so unit work runs under pcall: a hidden player is just skipped.
  if event == "UNIT_LEVEL" then
    pcall(onUnitLevel, arg1)
  elseif event == "PLAYER_LEVEL_UP" then
    local full = fullName("player")
    if type(arg1) == "number" then
      ownDing = { level = arg1, at = GetTime() }
      if not isSecret(arg1) then pcall(tellDing, arg1) end
    end
    if full and type(arg1) == "number" then react("self", full, arg1, "your level-up") end
  elseif event == "CHAT_MSG_ADDON" then
    pcall(onHeard, arg1, arg2, arg3, arg4)
  elseif event == "GROUP_ROSTER_UPDATE" then
    pcall(rememberGroup)
  elseif event == "PLAYER_TARGET_CHANGED" then
    pcall(remember, "target")
  elseif event == "UPDATE_MOUSEOVER_UNIT" then
    pcall(remember, "mouseover")
  elseif event == "PLAYER_FOCUS_CHANGED" then
    pcall(remember, "focus")
  elseif event == "NAME_PLATE_UNIT_ADDED" then
    if type(arg1) == "string" then pcall(remember, arg1) end
  elseif event == "GUILD_ROSTER_UPDATE" then
    pcall(scanGuild)
  elseif event == "PLAYER_REGEN_ENABLED" then
    fightEnded()
  elseif event == "PLAYER_LOGIN" then
    if not db then return end
    myRealm = (GetNormalizedRealmName and GetNormalizedRealmName()) or GetRealmName():gsub("%s", "")
    rememberMe()
    registerPrefix()
    buildPanel()
    if debugging then say("debug is on. /huzzah debug or the settings page switches it off.") end
    rememberGroup()
    remember("target")
    rosterLoop()
  end
end)

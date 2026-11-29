-- Hopscotch: counts every hop off the ground, per character and for the account.
local ADDON = ...

local db, me          -- HopscotchDB, and this character's entry in it
local counter, window
local refreshWindow = function() end  -- replaced once the window exists
local debugging = false
local switchDebug     -- switches debug on or off, from /hop debug or the Options tab

local function say(fmt, ...) print("|cff66ccffHopscotch|r: " .. format(fmt, ...)) end
local function dbg(fmt, ...) if debugging then say("|cff999999" .. fmt .. "|r", ...) end end

local function commas(n)
  local s = tostring(math.floor(n)):reverse():gsub("(%d%d%d)", "%1,"):reverse()
  return (s:gsub("^,", ""))
end

local function charKey(name, realm) return name .. "-" .. realm end

---------------------------------------------------------------------------
-- Who is who
--
-- Characters are told apart by character ID, never by name. On World of
-- Warcraft: Forever two characters can share a first name: UnitName gives
-- the first name and the surname as two values there (on Classic Era the
-- second is the realm, nil for yourself), and the realm name can be blank.
-- A name is only used for a character whose ID isn't known: one saved by
-- an older Hopscotch, or a player still running one.
---------------------------------------------------------------------------
-- Forever can hand out "secret" values that can't be read or compared.
local function isSecret(v) return issecretvalue ~= nil and issecretvalue(v) end
local function str(v) if not isSecret(v) and type(v) == "string" and v ~= "" then return v end end

local function isID(v) return type(v) == "string" and #v <= 40 and v:find("^Player%-[%w%-]+$") ~= nil end

local myGUID  -- this character's ID, nil if the game won't say

-- First name, surname, full name, realm and ID of the character played.
local function whoAmI()
  local first, surname = UnitName("player")
  first, surname = str(first) or UNKNOWN or "Unknown", str(surname)
  local gap = Constants and Constants.CharacterNameSeparatorConsts
  gap = str(type(gap) == "table" and gap.CHARACTERNAME_SURNAME_SEPARATOR) or " "
  local guid = str(UnitGUID and UnitGUID("player"))
  return first, surname, surname and (first .. gap .. surname) or first, str(GetRealmName()) or "",
         isID(guid) and guid or nil
end

local function addUp(to, from, field)
  if type(from[field]) == "number" then to[field] = (to[field] or 0) + from[field] end
end

local function addUpEach(to, from, field, best)
  if type(from[field]) ~= "table" then return end
  to[field] = to[field] or {}
  for k, v in pairs(from[field]) do
    if type(v) == "number" then
      to[field][k] = best and math.max(to[field][k] or 0, v) or ((to[field][k] or 0) + v)
    end
  end
end

-- Put everything one saved character entry counted into another.
local function fold(to, from)
  for _, field in ipairs({ "jumps", "timedJumps", "seconds", "perfectHops" }) do addUp(to, from, field) end
  if type(from.bestStreak) == "number" then to.bestStreak = math.max(to.bestStreak or 0, from.bestStreak) end
  addUpEach(to, from, "zones")
  addUpEach(to, from, "zoneSeconds")
  addUpEach(to, from, "zoneBest", true)
  if type(from.run) == "table" and (not to.run or (from.run.lastInside or 0) > (to.run.lastInside or 0)) then
    to.run = from.run
  end
end

-- Older versions filed a character under "<first name>-<realm>". Fold those
-- entries into the one under this character's ID: same first name, same
-- class, and the same realm or a blank one (Forever's realm name went blank,
-- which split each character in two). Same-name characters shared one old
-- entry, and it can't be split: the one of its class takes it.
local function claimOldEntries(mine, first, name, realm, class)
  for key, e in pairs(db.chars) do
    if e ~= mine and type(e) == "table" and not isID(key) then
      local oldFirst, oldRealm = key:match("^([^%-]*)%-(.*)$")
      if (oldFirst == first or oldFirst == name) and (e.class == nil or e.class == class)
         and (oldRealm == realm or oldRealm == "" or realm == "") then
        fold(mine, e)
        db.chars[key] = nil
      end
    end
  end
end

---------------------------------------------------------------------------
-- Counting
--
-- The jump key calls JumpOrAscendStart on press and AscendStop on release.
-- A press only counts if the player then leaves the ground soon after, so
-- presses in mid-air, presses while rooted and swimming upward don't count.
-- Holding the key bunny-hops, and each new take-off while held counts too.
---------------------------------------------------------------------------
local TAKEOFF_WINDOW = 0.3  -- seconds after a press in which leaving the ground counts
local HELD_TIMEOUT = 0.6    -- on the ground this long means the key isn't held any more

local held, pressedAt, falling, groundedFor = false, -math.huge, false, 0

---------------------------------------------------------------------------
-- Zones and dungeon runs
--
-- Every jump also counts toward the zone it happened in (dungeons are zones).
-- A run starts on entering a dungeon or raid and ends on leaving, but coming
-- back to the same one within RUN_GRACE (a corpse run, a repair trip)
-- continues it. The run in progress is saved on the character, so a reload
-- inside a dungeon doesn't lose it.
---------------------------------------------------------------------------
local RUN_GRACE = 15 * 60
local ZONE_CHECK_EVERY = 30
local KEEP_RUNS = 20
local RUN_TYPES = { party = true, raid = true }

local zone              -- the zone we're in now
local sessionZones = {} -- jumps per zone since login
local visitJumps = 0    -- jumps since entering this zone

---------------------------------------------------------------------------
-- Jumps per hour
--
-- Hopscotch keeps its own time online per character and per zone. A rate
-- only uses jumps counted while that time was kept (timedJumps), so jumps
-- from before tracking began don't inflate it. Rates hide until there's
-- enough time behind them to mean something.
---------------------------------------------------------------------------
local MIN_RATE_SECONDS = 5 * 60
local MAX_TICK = 120   -- never credit more than this between two ticks
local sessionStart, sessionJumps, lastTick = nil, 0, nil

local function perHour(jumps, seconds, minSeconds)
  if not jumps or not seconds or seconds < (minSeconds or MIN_RATE_SECONDS) then return nil end
  return math.floor(jumps * 3600 / seconds + 0.5)
end

local function rateText(jumps, seconds, minSeconds)
  local r = perHour(jumps, seconds, minSeconds)
  return r and (commas(r) .. "/h") or ""
end

local function sessionText()
  local text = format("This session: %s jumps", commas(sessionJumps))
  local r = sessionStart and perHour(sessionJumps, GetTime() - sessionStart)
  if r then text = text .. format(", %s per hour", commas(r)) end
  return text
end

-- Credit the time since the last tick to this character and zone.
local function addTime()
  local now = GetTime()
  if lastTick and me then
    local dt = math.min(now - lastTick, MAX_TICK)
    if dt > 0 then
      me.seconds = (me.seconds or 0) + dt
      if zone and zone ~= "" then me.zoneSeconds[zone] = (me.zoneSeconds[zone] or 0) + dt end
    end
  end
  lastTick = now
end

local function currentDungeon()
  local inside, kind = IsInInstance()
  if inside and RUN_TYPES[kind] then return GetRealZoneText() end
end

local function finishRun()
  local run = me.run
  if not run then return end
  me.run = nil
  local ended = run.lastInside or run.started
  local seconds = math.max(0, ended - run.started)
  table.insert(db.runs, 1, { dungeon = run.dungeon, char = me.name, ended = ended,
                             jumps = run.jumps, seconds = seconds })
  while #db.runs > KEEP_RUNS do table.remove(db.runs) end
  local d = db.dungeons[run.dungeon] or { runs = 0 }
  d.runs = (d.runs or 0) + 1
  d.fewest = math.min(d.fewest or run.jumps, run.jumps)
  d.most = math.max(d.most or run.jumps, run.jumps)
  db.dungeons[run.dungeon] = d
  say("%s run: %s jumps in %d min.", run.dungeon, commas(run.jumps), math.floor(seconds / 60 + 0.5))
end

-- Start, continue or finish the dungeon run to match where we are.
local function checkRun()
  local now, dungeon = time(), currentDungeon()
  local run = me.run
  if run then
    local expired = now - (run.lastInside or run.started) > RUN_GRACE
    if (dungeon and dungeon ~= run.dungeon) or expired then finishRun() end
  end
  if dungeon then
    me.run = me.run or { dungeon = dungeon, started = now, jumps = 0 }
    me.run.lastInside = now
  end
end

local function inRun()
  return me.run and zone == me.run.dungeon and currentDungeon() == me.run.dungeon
end

local function locationText()
  local mode = db.counter.location or "login"
  if mode == "off" or not zone or zone == "" then return nil end
  if inRun() then return format("%s run  %s", zone, commas(me.run.jumps)) end
  local n = mode == "visit" and visitJumps or (sessionZones[zone] or 0)
  return format("%s  %s", zone, commas(n))
end

local function updateCounter()
  if not counter then return end
  counter.text:SetText("|cffffd200Jumps|r  " .. commas(me.jumps))
  local where = locationText()
  local width = counter.text:GetStringWidth()
  if where then
    counter.where:SetText(where)
    counter.where:Show()
    width = math.max(width, counter.where:GetStringWidth())
    counter.text:ClearAllPoints()
    counter.text:SetPoint("TOP", 0, -6)
    counter:SetHeight(40)
  else
    counter.where:Hide()
    counter.text:ClearAllPoints()
    counter.text:SetPoint("CENTER")
    counter:SetHeight(24)
  end
  counter:SetWidth(width + 24)
end

local function onZoneChanged()
  local newZone = GetRealZoneText()
  if not newZone or newZone == "" then return end
  -- We were inside the run's dungeon until just now.
  if me.run and zone == me.run.dungeon then me.run.lastInside = time() end
  addTime()  -- the time so far belongs to the zone we're leaving
  if newZone ~= zone then
    zone = newZone
    visitJumps = 0
  end
  checkRun()
  updateCounter()
  refreshWindow()
end

local function zoneLoop()
  addTime()
  checkRun()
  updateCounter()
  refreshWindow()
  C_Timer.After(ZONE_CHECK_EVERY, zoneLoop)
end

local function countJump()
  me.jumps = me.jumps + 1
  me.timedJumps = (me.timedJumps or 0) + 1
  sessionJumps = sessionJumps + 1
  if zone and zone ~= "" then
    me.zones[zone] = (me.zones[zone] or 0) + 1
    sessionZones[zone] = (sessionZones[zone] or 0) + 1
  end
  visitJumps = visitJumps + 1
  if inRun() then
    me.run.jumps = me.run.jumps + 1
    me.run.lastInside = time()
  end
  updateCounter()
  refreshWindow()
end

---------------------------------------------------------------------------
-- Perfect hops and streaks
--
-- A perfect hop is a fresh press that leaves the ground within PERFECT_GAP of
-- landing (one frame at 60 FPS, measured in time so higher frame rates aren't
-- punished), or after a single frame on the ground, so low frame rates can
-- still get one. Holding the key makes the game re-jump on the landing frame
-- by itself, so held hops neither count as perfect nor break a streak.
---------------------------------------------------------------------------
local PERFECT_GAP = 0.020
local SHOW_STREAK = 3     -- streaks this long or longer get the pop-up
local POPUP_FADE = 1.5    -- seconds the pop-up stays after a streak ends

local landedAt
local groundFrames = 0    -- frames seen on the ground since the last landing
local streak, streakStartBest, bestSounded = 0, 0, false
local popup, popupToken = nil, 0

local function hidePopupSoon()
  popupToken = popupToken + 1
  local token = popupToken
  C_Timer.After(POPUP_FADE, function()
    if token == popupToken and popup then popup:Hide() end
  end)
end

local function showStreak()
  if not popup or streak < SHOW_STREAK then return end
  popupToken = popupToken + 1  -- cancels a pending fade
  local newBest = streak > streakStartBest
  popup.text:SetText(format("Perfect x%d!", streak))
  popup.sub:SetText("New best!")
  popup.sub:SetShown(newBest)
  popup:Show()
  if newBest and not bestSounded then
    bestSounded = true
    if PlaySound and SOUNDKIT and SOUNDKIT.IG_QUEST_LIST_COMPLETE then
      pcall(PlaySound, SOUNDKIT.IG_QUEST_LIST_COMPLETE)
    end
  end
end

local function endStreak()
  if streak >= SHOW_STREAK then hidePopupSoon() end
  streak = 0
end

local function perfectHop()
  if streak == 0 then streakStartBest, bestSounded = me.bestStreak or 0, false end
  streak = streak + 1
  me.perfectHops = (me.perfectHops or 0) + 1
  if streak > (me.bestStreak or 0) then me.bestStreak = streak end
  if zone and zone ~= "" and streak > (me.zoneBest[zone] or 0) then me.zoneBest[zone] = streak end
  showStreak()
end

-- Judge a counted hop that left the ground at time t.
local function judgeHop(t)
  if not landedAt then
    endStreak()
    return
  end
  if held and pressedAt < landedAt then
    dbg("held hop: streak unchanged")
    return
  end
  local gap = t - landedAt
  if gap <= PERFECT_GAP or groundFrames <= 1 then
    perfectHop()
    dbg("perfect hop, %d ms after landing (streak %d)", gap * 1000, streak)
  else
    dbg("hop %d ms after landing", gap * 1000)
    endStreak()
  end
end

local function canCount()
  return not IsSwimming() and not UnitIsDeadOrGhost("player") and not UnitOnTaxi("player")
end

local function ms(seconds) return math.floor(seconds * 1000 + 0.5) end

---------------------------------------------------------------------------
-- Hidden landings
--
-- A press on the exact landing frame makes the game land and jump again
-- inside that frame, so IsFalling() never reads false and no landing or
-- take-off is seen. Jumps on flat ground all last about the same time, so a
-- landing that comes one jump after the time a jump should have landed, with
-- the jump key down at that moment, was really two hops. They're counted
-- when that later landing confirms them.
---------------------------------------------------------------------------
local AIR_SAMPLES = 9        -- recent jump airtimes kept
local AIR_MIN_SAMPLES = 3    -- airtimes needed before hidden landings are looked for
local AIR_MIN, AIR_MAX = 0.4, 1.5  -- airtimes outside this aren't flat-ground jumps
local AIR_SLACK = 0.05       -- how far a hidden landing may be from where it's expected
local MAX_HIDDEN = 8         -- hidden landings in one stretch in the air

local takeOffAt              -- when the player last left the ground
local airCounted = false     -- that take-off was a counted hop
local airtimes = {}
local keyLog = {}            -- jump key presses since take-off: { down = t, up = t }

local function jumpAirtime()
  if #airtimes < AIR_MIN_SAMPLES then return end
  local sorted = {}
  for i, a in ipairs(airtimes) do sorted[i] = a end
  table.sort(sorted)
  return sorted[math.floor((#sorted + 1) / 2)]
end

local function learnAirtime(a)
  if a < AIR_MIN or a > AIR_MAX then return end
  tinsert(airtimes, a)
  if #airtimes > AIR_SAMPLES then tremove(airtimes, 1) end
end

-- The press that had the jump key down around time t, if any.
local function keyDownAround(t)
  for i = #keyLog, 1, -1 do
    local k = keyLog[i]
    if k.down <= t + AIR_SLACK and (not k.up or k.up >= t - AIR_SLACK) then return k end
  end
end

-- For a landing seen at time t, the hidden landings before it: a list of
-- { at = time, fresh = pressed right then rather than held }, or nil.
local function findHidden(t)
  local air = jumpAirtime()
  if not (air and airCounted and takeOffAt) then return end
  local found, from = {}, takeOffAt
  for _ = 1, MAX_HIDDEN + 1 do
    local left = t - from
    if math.abs(left - air) <= AIR_SLACK then
      return #found > 0 and found or nil
    end
    if left < air then return end
    local due = from + air
    local k = keyDownAround(due)
    if not k then return end
    local fresh = k.down >= due - AIR_SLACK
    local at = fresh and k.down or due
    found[#found + 1] = { at = at, fresh = fresh }
    from = at
  end
end

local function countHidden(found)
  for _, h in ipairs(found) do
    countJump()
    if h.fresh then
      perfectHop()
      dbg("hop %d, pressed on the landing frame %d ms after take-off: perfect (streak %d)",
          me.jumps, ms(h.at - takeOffAt), streak)
    else
      dbg("hop %d, held through a landing frame: streak unchanged", me.jumps)
    end
  end
end

local function onPress()
  held, pressedAt, groundedFor = true, GetTime(), 0
  if falling and takeOffAt then
    tinsert(keyLog, { down = pressedAt })
    dbg("jump pressed (in the air, %d ms after take-off)", ms(pressedAt - takeOffAt))
  else
    dbg("jump pressed (on the ground)")
  end
end

local function onRelease()
  held = false
  local k = keyLog[#keyLog]
  if k and not k.up then k.up = GetTime() end
end

local function onUpdate(_, elapsed)
  local nowFalling = IsFalling() and true or false
  if nowFalling and not falling then
    takeOffAt = GetTime()
    keyLog = held and { { down = pressedAt } } or {}
    local recent = GetTime() - pressedAt <= TAKEOFF_WINDOW
    airCounted = (held or recent) and canCount()
    if airCounted then
      countJump()
      dbg("hop %d", me.jumps)
      judgeHop(GetTime())
    else
      dbg("left the ground without a jump")
    end
  elseif falling and not nowFalling then
    local t = GetTime()
    if takeOffAt then dbg("landed after %d ms in the air", ms(t - takeOffAt)) end
    local found = findHidden(t)
    if found then
      if canCount() then countHidden(found) end
    elseif airCounted and takeOffAt then
      learnAirtime(t - takeOffAt)
    end
    landedAt, airCounted = t, false
  end
  if nowFalling then
    groundedFor, groundFrames = 0, 0
  else
    groundedFor, groundFrames = groundedFor + elapsed, groundFrames + 1
    if held and groundedFor > HELD_TIMEOUT then held = false end
  end
  falling = nowFalling
end

---------------------------------------------------------------------------
-- Sharing with other players
--
-- Hidden addon messages, prefix "Hopscotch", each starting with protocol "1":
--   1:S:<characterJumps>:<accountTotal>[:<bestStreak>[:<characterID>:<CLASS>]]   my numbers
--   1:SQ:...  the same, and please send yours
--   1:Q       please send yours
-- Answers to a request go back by whisper, so the guild isn't flooded.
-- Only the character you're on and the account total are shared, never alt names.
-- The character ID (0.4.0+) is what tells two players apart: names can be
-- written several ways, and on Forever two characters can share a first name.
---------------------------------------------------------------------------
local PREFIX = "Hopscotch"
local ANNOUNCE_GAP = 10           -- seconds between announcements on one channel
local UPDATE_EVERY = 60           -- seconds between sending changed numbers
local REPLY_GAP = 10              -- seconds between answers to the same player
local COMPARE_WAIT = 5            -- seconds to wait for a /hop compare answer
local FORGET_AFTER = 30 * 86400   -- drop players not heard from in this long
local MAX_JUMPS = 1000000000

local SOURCES = { GUILD = "guild", PARTY = "group", RAID = "group", INSTANCE_CHAT = "group", WHISPER = "whisper" }

local myKey                        -- "<full name>-<realm>": how a message of mine names me
local lastSent, lastReply, comparing = {}, {}, {}
local sentTotal, groupSize = nil, 0

local function accountTotal()
  local total = 0
  for _, e in pairs(db.chars) do total = total + e.jumps end
  return total
end

local function sharing() return db.share ~= false end

local function send(text, channel, target)
  if not (C_ChatInfo and C_ChatInfo.SendAddonMessage) then return end
  C_ChatInfo.SendAddonMessage(PREFIX, text, channel, target)
  dbg("sent %s to %s%s", text, channel, target and (" " .. target) or "")
end

local function myNumbers(kind, total)
  local text = format("1:%s:%d:%d:%d", kind, me.jumps, total, me.bestStreak or 0)
  if myGUID then text = text .. ":" .. myGUID .. ":" .. (me.class or "") end
  return text
end

local function groupChannel()
  if IsInRaid() then return "RAID" elseif IsInGroup() then return "PARTY" end
end

-- Tell a channel my numbers, and with ask, ask for theirs.
local function announce(channel, ask, force)
  if not channel or not sharing() then return end
  local now = GetTime()
  if not force and lastSent[channel] and now - lastSent[channel] < ANNOUNCE_GAP then return end
  lastSent[channel] = now
  sentTotal = accountTotal()
  send(myNumbers(ask and "SQ" or "S", sentTotal), channel)
end

local function sendUpdates()
  if sharing() and accountTotal() ~= sentTotal then
    if IsInGuild() then announce("GUILD", false, true) end
    announce(groupChannel(), false, true)
  end
  C_Timer.After(UPDATE_EVERY, sendUpdates)
end

local function reply(sender)
  if not sharing() then return end
  local now = GetTime()
  if lastReply[sender] and now - lastReply[sender] < REPLY_GAP then return end
  lastReply[sender] = now
  send(myNumbers("S", accountTotal()), "WHISPER", sender)
end

local function shortName(sender)
  if Ambiguate then return Ambiguate(sender, "none") end
  return (sender:gsub("%-.*$", ""))
end

local function fullName(sender)
  if sender:find("-", 1, true) then return sender end
  return sender .. "-" .. GetRealmName()
end

-- Where a player was heard, carried over from another entry for them.
local function absorb(to, from)
  for _, source in ipairs({ "guild", "group", "whisper" }) do
    if type(from[source]) == "number" then to[source] = math.max(to[source] or 0, from[source]) end
  end
end

local function remember(sender, guid, class, charJumps, total, channel, best)
  local name = shortName(sender)
  local key, p
  if guid then
    -- Known by ID from now on: take over what was known of them by name.
    key, p = guid, db.players[guid] or {}
    for k, old in pairs(db.players) do
      if not isID(k) and type(old) == "table" and old.name == name then
        absorb(p, old)
        db.players[k] = nil
      end
    end
  else
    -- An older Hopscotch sends no ID. If this name is already known by ID, it's them.
    for k, known in pairs(db.players) do
      if isID(k) and type(known) == "table" and known.name == name then key, p = k, known break end
    end
    if not key then
      key = fullName(sender)
      p = db.players[key] or {}
    end
  end
  local source = SOURCES[channel] or "whisper"
  p.name, p.charJumps, p.total, p.seen = name, charJumps, total, time()
  p.best = best
  p.class = class or p.class
  p[source], p.source = p.seen, source
  db.players[key] = p

  local asked = comparing[name:lower()]
  if asked then
    comparing[name:lower()] = nil
    say("%s: %s on this character, %s on the account.", name, commas(charJumps), commas(total))
  end
  refreshWindow()
end

-- Is this sender me? Only asked of a message that carries no character ID.
local function isMe(sender)
  return fullName(sender) == myKey or shortName(sender) == me.name
end

local function onAddonMessage(prefix, text, channel, sender)
  if isSecret(prefix) or prefix ~= PREFIX then return end
  if isSecret(text) or isSecret(sender) or isSecret(channel) then return end
  if type(text) ~= "string" or type(sender) ~= "string" then return end
  local kind, rest = text:match("^1:(%u+):?(.*)$")
  if not kind then return end
  -- Fields: character jumps, account total, then (0.3.0+) best streak, then
  -- (0.4.0+) character ID and class. Newer versions may add more; ignore them.
  local charJumps, total, best, guid, class = rest:match("^(%d+):(%d+):?(%d*):?([^:]*):?([^:]*)")
  if not isID(guid) then guid = nil end
  -- The game sends my own guild and group messages back to me.
  if guid and myGUID then
    if guid == myGUID then return end
  elseif isMe(sender) then
    return
  end
  dbg("heard %s from %s on %s", text, sender, tostring(channel))
  if kind == "S" or kind == "SQ" then
    charJumps, total, best = tonumber(charJumps), tonumber(total), tonumber(best)
    if charJumps and total and charJumps <= total and total <= MAX_JUMPS then
      if best and best > charJumps then best = nil end
      if not (class and #class <= 20 and class:find("^%u+$")) then class = nil end
      remember(sender, guid, class, charJumps, total, channel, best)
    end
  end
  if kind == "Q" or kind == "SQ" then reply(sender) end
end

local function onGroupChanged()
  local size = GetNumGroupMembers()
  if size > groupSize and size > 1 then announce(groupChannel(), true) end
  groupSize = size
  refreshWindow()
end

local function startSharing()
  if IsInGuild() then announce("GUILD", true) end
  groupSize = GetNumGroupMembers()
  if groupSize > 1 then announce(groupChannel(), true) end
  C_Timer.After(UPDATE_EVERY, sendUpdates)
end

local function compare(name)
  name = strtrim(name or "")
  if name == "" then
    say("type a name: /hop compare <name>")
    return
  end
  local key = shortName(name):lower()
  comparing[key] = true
  send("1:Q", "WHISPER", name)
  C_Timer.After(COMPARE_WAIT, function()
    if comparing[key] then
      comparing[key] = nil
      say("no answer from %s. They may be offline, or not running Hopscotch.", name)
    end
  end)
end

local function forgetOldPlayers()
  local cutoff = time() - FORGET_AFTER
  for key, p in pairs(db.players) do
    if type(p) ~= "table" or type(p.name) ~= "string" or (p.seen or 0) < cutoff then db.players[key] = nil end
  end
end

-- Older versions listed some players twice, and listed you: a message of
-- your own wasn't recognised when its sender was written with a surname,
-- and a name was filed again when Forever's realm name went blank.
local function tidyPlayers()
  local mineToo = { [me.name] = true }
  for key, e in pairs(db.chars) do
    if isID(key) and type(e) == "table" and e.name and (e.realm or "") == (me.realm or "") then mineToo[e.name] = true end
  end
  local newest = {}  -- name to the key of the entry heard from last
  for key, p in pairs(db.players) do
    if db.chars[key] or (not isID(key) and mineToo[p.name]) then
      db.players[key] = nil
    elseif not isID(key) then
      local other = newest[p.name]
      if not other then
        newest[p.name] = key
      else
        local keep, drop = other, key
        if (p.seen or 0) > (db.players[other].seen or 0) then keep, drop = key, other end
        absorb(db.players[keep], db.players[drop])
        db.players[drop] = nil
        newest[p.name] = keep
      end
    end
  end
end

-- Character IDs of the group, to find the players in it.
local function groupIDs()
  local ids = {}
  local function look(unit)
    local id = str(UnitGUID(unit))
    if id then ids[id] = true end
  end
  if IsInRaid() then
    for i = 1, 40 do pcall(look, "raid" .. i) end
  else
    for i = 1, 4 do pcall(look, "party" .. i) end
  end
  return ids
end

local function ago(seconds)
  if seconds < 300 then return "just now" end
  if seconds < 3600 then return format("%d min ago", seconds / 60) end
  if seconds < 86400 then
    local h = math.floor(seconds / 3600)
    return h == 1 and "1 hour ago" or format("%d hours ago", h)
  end
  local d = math.floor(seconds / 86400)
  return d == 1 and "1 day ago" or format("%d days ago", d)
end

---------------------------------------------------------------------------
-- On-screen counter
---------------------------------------------------------------------------
local function savePosition()
  local point, _, relPoint, x, y = counter:GetPoint(1)
  if not point then return end
  db.counter.point, db.counter.relPoint = point, relPoint
  db.counter.x, db.counter.y = math.floor(x + 0.5), math.floor(y + 0.5)
end

local function placeCounter()
  local c = db.counter
  counter:ClearAllPoints()
  counter:SetPoint(c.point or "TOP", UIParent, c.relPoint or c.point or "TOP", c.x or 0, c.y or -120)
end

local function setCounterShown(shown)
  db.counter.hidden = not shown or nil
  counter:SetShown(shown)
  refreshWindow()
end

local function setLocked(locked)
  db.counter.locked = locked or nil
  refreshWindow()
end

local toggleWindow

local function buildCounter()
  counter = CreateFrame("Button", "HopscotchCounter", UIParent, "BackdropTemplate")
  counter:SetSize(90, 24)
  counter:SetFrameStrata("MEDIUM")
  counter:SetClampedToScreen(true)
  counter:SetMovable(true)
  counter:EnableMouse(true)
  counter:RegisterForDrag("LeftButton")
  counter:RegisterForClicks("LeftButtonUp")
  if counter.SetBackdrop then
    counter:SetBackdrop({
      bgFile = "Interface\\Tooltips\\UI-Tooltip-Background",
      edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
      tile = true, tileSize = 16, edgeSize = 12,
      insets = { left = 3, right = 3, top = 3, bottom = 3 },
    })
    counter:SetBackdropColor(0, 0, 0, 0.6)
    counter:SetBackdropBorderColor(0.6, 0.6, 0.6, 0.8)
  end
  counter.text = counter:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
  counter.text:SetPoint("CENTER")
  counter.where = counter:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  counter.where:SetPoint("BOTTOM", 0, 7)
  counter.where:SetTextColor(0.75, 0.75, 0.75)

  counter:SetScript("OnDragStart", function(self)
    if not db.counter.locked then self:StartMoving() end
  end)
  counter:SetScript("OnDragStop", function(self)
    self:StopMovingOrSizing()
    savePosition()
  end)
  counter:SetScript("OnClick", function() toggleWindow() end)
  counter:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
    GameTooltip:SetText("Hopscotch")
    GameTooltip:AddLine("Click to see every character's jumps.", 1, 1, 1)
    GameTooltip:AddLine(sessionText(), 1, 0.82, 0)
    if not db.counter.locked then GameTooltip:AddLine("Drag to move.", 1, 1, 1) end
    GameTooltip:Show()
  end)
  counter:SetScript("OnLeave", function() GameTooltip:Hide() end)

  placeCounter()
  updateCounter()
  counter:SetShown(not db.counter.hidden)

  popup = CreateFrame("Frame", "HopscotchPopup", UIParent)
  popup:SetSize(220, 44)
  popup:SetPoint("BOTTOM", counter, "TOP", 0, 4)
  popup:SetFrameStrata("HIGH")
  popup:EnableMouse(false)
  popup.text = popup:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
  popup.text:SetPoint("TOP", 0, -4)
  popup.text:SetTextColor(1, 0.82, 0)
  popup.sub = popup:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  popup.sub:SetPoint("TOP", popup.text, "BOTTOM", 0, -2)
  popup.sub:SetTextColor(0.4, 1, 0.4)
  popup:Hide()
end

---------------------------------------------------------------------------
-- Window
--
-- A summary strip, five tabs, and under them a table or the options.
-- A table is a fixed set of rows moved through with the mouse wheel or its
-- bar. A click on a column heading sorts by it, a second click turns it
-- round. The tab and each table's sorting are kept in HopscotchDB.window.
---------------------------------------------------------------------------
local function displayName(e)
  local name = e.name or "?"
  if (e.realm or "") ~= "" then name = name .. " - " .. e.realm end
  return name
end

StaticPopupDialogs.HOPSCOTCH_REMOVE = {
  text = "Remove %s from Hopscotch?\nTheir %s jumps come off the account total.",
  button1 = REMOVE or "Remove",
  button2 = CANCEL or "Cancel",
  OnAccept = function(_, key)
    if db and key and db.chars[key] ~= me then
      db.chars[key] = nil
      refreshWindow()
    end
  end,
  timeout = 0,
  whileDead = true,
  hideOnEscape = true,
  preferredIndex = 3,
}

local function setLocation(mode)
  db.counter.location = mode ~= "login" and mode or nil
  updateCounter()
  refreshWindow()
end

local function setShare(on)
  if on then
    db.share = nil
    sentTotal = nil  -- send our numbers with the next update
  else
    db.share = false
  end
  refreshWindow()
end

do
  local WIDTH, HEIGHT, LEFT = 620, 500, 14
  local TABLE_WIDTH, ROW_HEIGHT = 570, 20
  local WHEEL_STEP = 3              -- rows per notch of the mouse wheel
  local HIGHLIGHT = "Interface\\QuestFrame\\UI-QuestTitleHighlight"
  local ARROW_UP, ARROW_DOWN = "Interface\\Buttons\\UI-ScrollBar-ScrollUpButton-Up",
                               "Interface\\Buttons\\UI-ScrollBar-ScrollDownButton-Up"
  local GREY, YOU = "|cff808080", " |cff66ccff(you)|r"
  local NOTHING = {}                -- what a row holds when it shows nothing

  local TABS = { { "chars", "Characters" }, { "players", "Players" }, { "places", "Places" },
                 { "runs", "Runs" }, { "options", "Options" } }

  -- A table's columns, left to right. align = "RIGHT" is for numbers, and
  -- desc = true sorts largest first on the first click.
  local COLUMNS = {
    chars = {
      { key = "name", label = "Character", width = 200, font = "GameFontHighlight" },
      { key = "class", label = "Class", width = 90 },
      { key = "jumps", label = "Jumps", width = 80, align = "RIGHT", desc = true, font = "GameFontHighlight" },
      { key = "rate", label = "Per hour", width = 70, align = "RIGHT", desc = true },
      { key = "perfect", label = "Perfect", width = 60, align = "RIGHT", desc = true },
      { key = "best", label = "Best", width = 46, align = "RIGHT", desc = true },
    },
    players = {
      { key = "rank", label = "#", width = 30, align = "RIGHT" },
      { key = "name", label = "Player", width = 190, font = "GameFontHighlight" },
      { key = "charJumps", label = "Character", width = 86, align = "RIGHT", desc = true },
      { key = "total", label = "Account", width = 90, align = "RIGHT", desc = true, font = "GameFontHighlight" },
      { key = "best", label = "Best", width = 46, align = "RIGHT", desc = true },
      { key = "heard", label = "Heard", width = 128, desc = true },
    },
    places = {
      { key = "name", label = "Place", width = 250, font = "GameFontHighlight" },
      { key = "kind", label = "Kind", width = 80 },
      { key = "jumps", label = "Jumps", width = 90, align = "RIGHT", desc = true, font = "GameFontHighlight" },
      { key = "rate", label = "Per hour", width = 80, align = "RIGHT", desc = true },
      { key = "best", label = "Best streak", width = 70, align = "RIGHT", desc = true },
    },
    runs = {
      { key = "name", label = "Dungeon", width = 140, font = "GameFontHighlight" },
      { key = "char", label = "Character", width = 110 },
      { key = "when", label = "When", width = 80, desc = true },
      { key = "jumps", label = "Jumps", width = 54, align = "RIGHT", desc = true, font = "GameFontHighlight" },
      { key = "time", label = "Time", width = 52, align = "RIGHT", desc = true },
      { key = "rate", label = "Per hour", width = 54, align = "RIGHT", desc = true },
      { key = "record", label = "Fewest - most", width = 80, align = "RIGHT" },
    },
  }
  local DEFAULT_SORT = { chars = "jumps", players = "total", places = "jumps", runs = "when" }
  local FOOT = {
    chars = "X takes an old character off the list.",
    players = "Click a heading to sort. Click a player to ask for fresh numbers.",
    places = "Dungeons and raids count as places.",
    runs = "The last 20 runs are kept, with each dungeon's fewest and most jumps.",
    options = "/hop help lists every command.",
  }

  local tables = {}                           -- by tab
  local search = { players = "", places = "" }  -- what's typed in each search box, in lower case

  local function plural(n, one, many) return n == 1 and ("1 " .. one) or (commas(n) .. " " .. many) end

  local function classColor(token)
    return type(RAID_CLASS_COLORS) == "table" and RAID_CLASS_COLORS[token or ""] or nil
  end

  local function className(token)
    if not token then return "" end
    local names = LOCALIZED_CLASS_NAMES_MALE
    return str(type(names) == "table" and names[token]) or (token:sub(1, 1) .. token:sub(2):lower())
  end

  local function nameInGroup(name)
    local inParty = UnitInParty and UnitInParty(name)
    local inRaid = UnitInRaid and UnitInRaid(name)
    return (inParty or inRaid) and true or false
  end

  -- How a table is sorted: { key = column, reverse = turned round }.
  local function sortOf(tab)
    local s = db.window.sort[tab]
    local known = false
    if type(s) == "table" then
      for _, column in ipairs(COLUMNS[tab]) do known = known or column.key == s.key end
    end
    if not known then
      s = { key = DEFAULT_SORT[tab] }
      db.window.sort[tab] = s
    end
    s.reverse = s.reverse and true or false
    return s
  end

  -------------------------------------------------------------------------
  -- What each table lists. An item has the text for each column (cells),
  -- the values to sort by (sort; nil is "not known" and sorts last), and
  -- tie, which settles equal values so the order never flickers.
  -------------------------------------------------------------------------
  local items = {}

  function items.chars()
    local list = {}
    for key, e in pairs(db.chars) do
      local name = e.name or "?"
      local label = name
      if (e.realm or "") ~= "" then label = label .. " " .. GREY .. "- " .. e.realm .. "|r" end
      if e == me then label = label .. YOU end
      local jumps, perfect, best = e.jumps or 0, e.perfectHops or 0, e.bestStreak or 0
      local rate = perHour(e.timedJumps, e.seconds)
      list[#list + 1] = {
        tie = key, key = key, entry = e, you = e == me, removable = e ~= me, color = classColor(e.class),
        cells = { name = label, class = className(e.class), jumps = commas(jumps),
                  rate = rate and (commas(rate) .. "/h") or "",
                  perfect = perfect > 0 and commas(perfect) or "", best = best > 0 and tostring(best) or "" },
        sort = { name = name:lower(), class = className(e.class):lower(), jumps = jumps, rate = rate,
                 perfect = perfect, best = best },
      }
    end
    return list, plural(#list, "character", "characters")
  end

  function items.players()
    local list, now, filter = {}, time(), window.filter
    local ids = filter == "group" and groupIDs() or NOTHING
    for key, p in pairs(db.players) do
      local keep = filter == "all"
        or (filter == "guild" and p.guild ~= nil)
        or (filter == "group" and (ids[key] or nameInGroup(p.name)))
      if keep then
        local charJumps, total, best = p.charJumps or 0, p.total or 0, p.best or 0
        list[#list + 1] = {
          tie = key, target = p.name, you = false, color = classColor(p.class),
          cells = { name = p.name, charJumps = commas(charJumps), total = commas(total),
                    best = best > 0 and tostring(best) or "",
                    heard = (p.source or "whisper") .. ", " .. ago(now - (p.seen or now)) },
          sort = { name = p.name:lower(), charJumps = charJumps, total = total, best = best, heard = p.seen or 0 },
        }
      end
    end
    local total, best = accountTotal(), me.bestStreak or 0
    list[#list + 1] = {
      tie = "", you = true, color = classColor(me.class),
      cells = { name = me.name .. YOU, charJumps = commas(me.jumps), total = commas(total),
                best = best > 0 and tostring(best) or "", heard = "" },
      sort = { name = me.name:lower(), charJumps = me.jumps, total = total, best = best, heard = now + 1 },
    }
    -- The rank is by account total among everyone the filter lets through,
    -- whatever is typed in the search box and however the list is sorted.
    table.sort(list, function(a, b)
      if a.sort.total ~= b.sort.total then return a.sort.total > b.sort.total end
      if a.sort.name ~= b.sort.name then return a.sort.name < b.sort.name end
      return a.tie < b.tie
    end)
    local kept, text = {}, search.players
    for rank, item in ipairs(list) do
      item.cells.rank, item.sort.rank = tostring(rank), rank
      if text == "" or item.sort.name:find(text, 1, true) then kept[#kept + 1] = item end
    end
    if #kept < #list then return kept, format("%d of %s", #kept, plural(#list, "player", "players")) end
    return kept, plural(#list, "player", "players")
  end

  function items.places()
    local totals, seconds, bests = {}, {}, {}
    local chars = window.placesScope == "account" and db.chars or { me }
    for _, e in pairs(chars) do
      for z, n in pairs(e.zones or NOTHING) do totals[z] = (totals[z] or 0) + n end
      for z, t in pairs(e.zoneSeconds or NOTHING) do seconds[z] = (seconds[z] or 0) + t end
      for z, b in pairs(e.zoneBest or NOTHING) do bests[z] = math.max(bests[z] or 0, b) end
    end
    local list, text, all = {}, search.places, 0
    for z, n in pairs(totals) do
      all = all + 1
      if text == "" or z:lower():find(text, 1, true) then
        local rate, best, dungeon = perHour(n, seconds[z]), bests[z] or 0, db.dungeons[z] ~= nil
        list[#list + 1] = {
          tie = z, you = false,
          cells = { name = z, kind = dungeon and "Dungeon" or "", jumps = commas(n),
                    rate = rate and (commas(rate) .. "/h") or "", best = best > 0 and tostring(best) or "" },
          sort = { name = z:lower(), kind = dungeon and 1 or 2, jumps = n, rate = rate, best = best },
        }
      end
    end
    if #list < all then return list, format("%d of %s", #list, plural(all, "place", "places")) end
    return list, plural(all, "place", "places")
  end

  function items.runs()
    local list, now = {}, time()
    for i, run in ipairs(db.runs) do
      local dungeon, char = tostring(run.dungeon or "?"), tostring(run.char or "?")
      local jumps, seconds = run.jumps or 0, run.seconds or 0
      local rate = perHour(jumps, seconds, 60)
      local d = db.dungeons[dungeon]
      local record = type(d) == "table" and d.fewest and d.most
      list[#list + 1] = {
        tie = format("%03d", i), you = false,
        cells = { name = dungeon, char = char, when = ago(now - (run.ended or now)), jumps = commas(jumps),
                  time = format("%d min", math.floor(seconds / 60 + 0.5)),
                  rate = rate and (commas(rate) .. "/h") or "",
                  record = record and (commas(d.fewest) .. " - " .. commas(d.most)) or "" },
        sort = { name = dungeon:lower(), char = char:lower(), when = run.ended or 0, jumps = jumps,
                 time = seconds, rate = rate, record = record and d.fewest or nil },
      }
    end
    return list, plural(#list, "run", "runs")
  end

  -------------------------------------------------------------------------
  -- Tables
  -------------------------------------------------------------------------
  local function sortItems(t)
    local s = sortOf(t.tab)
    local key, desc = s.key, false
    for _, column in ipairs(t.columns) do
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

  local function drawTable(t)
    local list = t.items
    local last = math.max(0, #list - t.rowCount)
    t.offset = math.max(0, math.min(t.offset, last))
    for i, row in ipairs(t.rows) do
      local item = list[t.offset + i]
      row.item = item or NOTHING
      if item then
        for _, column in ipairs(t.columns) do row[column.key]:SetText(item.cells[column.key] or "") end
        local c = item.color
        if c then row.name:SetTextColor(c.r, c.g, c.b) else row.name:SetTextColor(1, 1, 1) end
        row.you:SetShown(item.you)
        row.stripe:SetShown(not item.you and (t.offset + i) % 2 == 0)
        if row.remove then row.remove:SetShown(item.removable or false) end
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
    local s = sortOf(t.tab)
    for key, header in pairs(t.headers) do
      header.arrow:SetShown(key == s.key)
      if key == s.key then
        local desc = header.desc ~= s.reverse
        header.arrow:SetTexture(desc and ARROW_DOWN or ARROW_UP)
      end
    end
    t.empty:SetShown(#list == 0)
  end

  -- Build the table for a tab: its headings at `top` (down from the window's
  -- top edge), then rowCount rows. onClick, if given, gets a clicked row's item.
  local function makeTable(tab, rowCount, top, onClick)
    local view = window.views[tab]
    local t = { tab = tab, columns = COLUMNS[tab], rowCount = rowCount, items = {}, offset = 0, syncing = false,
                headers = {}, rows = {} }
    tables[tab] = t

    local x = 0
    for _, column in ipairs(t.columns) do
      column.x = x
      x = x + column.width
      local right = column.align == "RIGHT"
      local header = CreateFrame("Button", nil, view)
      header:SetSize(column.width, 18)
      header:SetPoint("TOPLEFT", window, "TOPLEFT", LEFT + column.x, top)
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
        local s = sortOf(tab)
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
    local rule = view:CreateTexture(nil, "ARTWORK")
    rule:SetColorTexture(1, 0.82, 0, 0.25)
    rule:SetSize(TABLE_WIDTH, 1)
    rule:SetPoint("TOPLEFT", window, "TOPLEFT", LEFT, top - 18)

    t.frame = CreateFrame("Frame", nil, view)
    t.frame:SetPoint("TOPLEFT", window, "TOPLEFT", LEFT, top - 20)
    t.frame:SetSize(TABLE_WIDTH, rowCount * ROW_HEIGHT)
    t.frame:EnableMouseWheel(true)
    t.frame:SetScript("OnMouseWheel", function(_, delta)
      t.offset = t.offset - delta * WHEEL_STEP
      drawTable(t)
    end)
    for i = 1, rowCount do
      local row = CreateFrame("Button", nil, t.frame)
      row:SetSize(TABLE_WIDTH, ROW_HEIGHT)
      row:SetPoint("TOPLEFT", 0, -(i - 1) * ROW_HEIGHT)
      row:SetHighlightTexture(HIGHLIGHT, "ADD")
      row.stripe = row:CreateTexture(nil, "BACKGROUND")
      row.stripe:SetAllPoints()
      row.stripe:SetColorTexture(1, 1, 1, 0.04)
      row.you = row:CreateTexture(nil, "BACKGROUND")
      row.you:SetAllPoints()
      row.you:SetColorTexture(0.25, 0.5, 1, 0.2)
      for _, column in ipairs(t.columns) do
        local cell = row:CreateFontString(nil, "ARTWORK", column.font or "GameFontHighlightSmall")
        cell:SetPoint("LEFT", column.x + 4, 0)
        cell:SetWidth(column.width - 8)
        cell:SetJustifyH(column.align or "LEFT")
        cell:SetWordWrap(false)
        row[column.key] = cell
      end
      row.item, row.remove = NOTHING, false
      if onClick then
        row:SetScript("OnClick", function(self)
          if self.item ~= NOTHING then onClick(self.item) end
        end)
      end
      t.rows[i] = row
    end

    t.empty = t.frame:CreateFontString(nil, "ARTWORK", "GameFontDisable")
    t.empty:SetPoint("TOP", 0, -40)
    t.empty:SetWidth(420)
    t.empty:Hide()

    t.bar = CreateFrame("Slider", nil, view)
    t.bar:SetPoint("TOPLEFT", t.frame, "TOPRIGHT", 4, 0)
    t.bar:SetSize(16, rowCount * ROW_HEIGHT)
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
      drawTable(t)
    end)
    return t
  end

  -------------------------------------------------------------------------
  -- The parts around the tables
  -------------------------------------------------------------------------
  local function button(parent, name, label, width, onClick)
    local b = CreateFrame("Button", name, parent, "UIPanelButtonTemplate")
    b:SetSize(width, 22)
    b:SetText(label)
    b:SetScript("OnClick", onClick)
    return b
  end

  local function checkbox(parent, name, label, x, y, onClick)
    local box = CreateFrame("CheckButton", name, parent, "UICheckButtonTemplate")
    box:SetSize(24, 24)
    box:SetPoint("TOPLEFT", window, "TOPLEFT", x, y)
    local text = box:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
    text:SetPoint("LEFT", box, "RIGHT", 2, 1)
    text:SetText(label)
    box:SetScript("OnClick", function(self) onClick(self:GetChecked() and true or false) end)
    return box
  end

  local function label(parent, font, text, x, y)
    local l = parent:CreateFontString(nil, "ARTWORK", font)
    l:SetPoint("TOPLEFT", window, "TOPLEFT", x, y)
    l:SetJustifyH("LEFT")
    l:SetText(text)
    return l
  end

  local function searchBox(tab, name, hint)
    local box = CreateFrame("EditBox", name, window.views[tab], "SearchBoxTemplate")
    box:SetSize(170, 20)
    box:SetPoint("TOPRIGHT", window, "TOPRIGHT", -18, -105)
    box:SetAutoFocus(false)
    box:SetMaxLetters(30)
    if type(box.Instructions) == "table" then box.Instructions:SetText(hint) end
    -- Hooked, not set: the box's own script shows its hint and its clear button.
    box:HookScript("OnTextChanged", function(self)
      local text = strtrim(self:GetText() or ""):lower()
      if text == search[tab] then return end
      search[tab] = text
      tables[tab].offset = 0
      refreshWindow()
    end)
    return box
  end

  -- One box of the summary strip: a small label, a large number, a grey note.
  local function summaryBox(i)
    local box = CreateFrame("Frame", nil, window)
    box:SetSize(142, 42)
    box:SetPoint("TOPLEFT", LEFT + (i - 1) * 150, -28)
    local shade = box:CreateTexture(nil, "BACKGROUND")
    shade:SetAllPoints()
    shade:SetColorTexture(0, 0, 0, 0.3)
    box.label = box:CreateFontString(nil, "ARTWORK", "GameFontNormalSmall")
    box.label:SetPoint("TOPLEFT", 8, -5)
    box.label:SetWidth(128)
    box.label:SetJustifyH("LEFT")
    box.label:SetWordWrap(false)
    box.value = box:CreateFontString(nil, "ARTWORK", "GameFontHighlightLarge")
    box.value:SetPoint("BOTTOMLEFT", 8, 5)
    box.note = box:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    box.note:SetPoint("BOTTOMLEFT", box.value, "BOTTOMRIGHT", 5, 1)
    return box
  end

  local function showView(tab)
    window.tab, db.window.tab = tab, tab
    refreshWindow()
  end

  local function askPlayer(item)
    if item.you or not item.target then return end
    say("asking %s for their jumps.", item.target)
    compare(item.target)
  end

  local function build()
    window = CreateFrame("Frame", "HopscotchWindow", UIParent, "BasicFrameTemplateWithInset")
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
    if type(window.TitleText) == "table" then window.TitleText:SetText("Hopscotch") end
    tinsert(UISpecialFrames, "HopscotchWindow")  -- Escape closes it

    window.tables = tables
    window.filter, window.placesScope, window.tab = "all", "char", "chars"

    window.summary = {}
    for i, key in ipairs({ "char", "session", "perfect", "account" }) do window.summary[key] = summaryBox(i) end
    window.summary.char.note:SetText("jumps")
    window.summary.session.label:SetText("This session")
    window.summary.perfect.label:SetText("Perfect hops")
    window.total, window.totalRate = window.summary.account.value, window.summary.account.note

    window.tabs, window.views = {}, {}
    for i, tab in ipairs(TABS) do
      local key = tab[1]
      if key == db.window.tab then window.tab = key end
      local b = CreateFrame("Button", "HopscotchWindowTab" .. tab[2], window)
      b:SetSize(100, 22)
      b:SetPoint("TOPLEFT", LEFT + (i - 1) * 104, -76)
      b:SetHighlightTexture(HIGHLIGHT, "ADD")
      local back = b:CreateTexture(nil, "BACKGROUND")
      back:SetAllPoints()
      back:SetColorTexture(1, 1, 1, 0.06)
      b.line = b:CreateTexture(nil, "ARTWORK")
      b.line:SetColorTexture(1, 0.82, 0, 1)
      b.line:SetHeight(2)
      b.line:SetPoint("BOTTOMLEFT")
      b.line:SetPoint("BOTTOMRIGHT")
      b.label = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
      b.label:SetPoint("CENTER")
      b.label:SetText(tab[2])
      b.selected = false
      b:SetScript("OnClick", function() showView(key) end)
      window.tabs[key] = b

      local view = CreateFrame("Frame", nil, window)
      view:SetAllPoints()
      window.views[key] = view
    end
    local rule = window:CreateTexture(nil, "ARTWORK")
    rule:SetColorTexture(1, 1, 1, 0.15)
    rule:SetHeight(1)
    rule:SetPoint("TOPLEFT", LEFT, -98)
    rule:SetPoint("TOPRIGHT", -LEFT, -98)

    -- Characters: every character on the account, with an X to drop an old one.
    local chars = makeTable("chars", 16, -104)
    for _, row in ipairs(chars.rows) do
      row.remove = CreateFrame("Button", nil, row, "UIPanelButtonTemplate")
      row.remove:SetSize(20, 16)
      row.remove:SetPoint("RIGHT", -2, 0)
      row.remove:SetText("X")
      row.remove:SetScript("OnClick", function(self)
        local item = self:GetParent().item
        if item.key then
          StaticPopup_Show("HOPSCOTCH_REMOVE", displayName(item.entry), commas(item.entry.jumps or 0), item.key)
        end
      end)
    end

    -- Players: everyone heard from, with filters and a search box above.
    makeTable("players", 15, -132, askPlayer)
    tables.players.empty:SetText("No players match.")
    window.filters = {}
    for i, f in ipairs({ { "all", "All" }, { "guild", "Guild" }, { "group", "Group" } }) do
      local key = f[1]
      local b = button(window.views.players, "HopscotchWindowFilter" .. f[2], f[2], 64, function()
        window.filter = key
        tables.players.offset = 0
        refreshWindow()
      end)
      b:SetPoint("TOPLEFT", window, "TOPLEFT", LEFT + (i - 1) * 68, -104)
      window.filters[key] = b
    end
    window.playerSearch = searchBox("players", "HopscotchWindowPlayerSearch", "Search players")

    -- Places: jumps by zone, for this character or the whole account.
    makeTable("places", 15, -132)
    window.scopeButtons = {}
    for i, f in ipairs({ { "char", "This character", "Char" }, { "account", "Account", "Account" } }) do
      local key = f[1]
      local b = button(window.views.places, "HopscotchWindowScope" .. f[3], f[2], 110, function()
        window.placesScope = key
        tables.places.offset = 0
        refreshWindow()
      end)
      b:SetPoint("TOPLEFT", window, "TOPLEFT", LEFT + (i - 1) * 114, -104)
      window.scopeButtons[key] = b
    end
    window.placeSearch = searchBox("places", "HopscotchWindowPlaceSearch", "Search places")

    -- Runs: the dungeon runs kept.
    makeTable("runs", 16, -104)
    tables.runs.empty:SetText("No dungeon runs yet. A run starts when you enter a dungeon or raid.")

    -- Options.
    local options = window.views.options
    label(options, "GameFontNormal", "Counter", 20, -112)
    window.showBox = checkbox(options, "HopscotchWindowShow", "Show the counter on screen", 20, -132, setCounterShown)
    window.lockBox = checkbox(options, "HopscotchWindowLock", "Lock the counter in place", 20, -158, setLocked)
    label(options, "GameFontHighlight", "Second line on the counter, your jumps where you are:", 24, -194)
    window.locationButtons = {}
    for i, f in ipairs({ { "login", "Since login", "Login" }, { "visit", "This visit", "Visit" }, { "off", "Off", "Off" } }) do
      local key = f[1]
      local b = button(options, "HopscotchWindowLocation" .. f[3], f[2], 100, function() setLocation(key) end)
      b:SetPoint("TOPLEFT", window, "TOPLEFT", 24 + (i - 1) * 104, -214)
      window.locationButtons[key] = b
    end
    label(options, "GameFontNormal", "Sharing", 20, -262)
    window.shareBox = checkbox(options, "HopscotchWindowShare", "Share my jumps with my guild and group", 20, -282, setShare)
    local note = label(options, "GameFontDisableSmall",
      "Only the character you're on and your account total are sent, never your other characters' names.\n"
      .. "With this off you still see what others share.", 50, -310)
    note:SetWidth(520)
    note:SetSpacing(3)
    label(options, "GameFontNormal", "Help", 20, -356)
    window.debugBox = checkbox(options, "HopscotchWindowDebug", "Debug messages", 20, -376,
                               function(on) switchDebug(on) end)
    local debugNote = label(options, "GameFontDisableSmall",
      "Prints each jump press, each hop and each shared message in chat, to check what counts.\n"
      .. "Same as /hop debug. Stays on until you switch it off.", 50, -404)
    debugNote:SetWidth(520)
    debugNote:SetSpacing(3)

    window.footLeft = window:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
    window.footLeft:SetPoint("BOTTOMLEFT", LEFT + 4, 14)
    window.footRight = window:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
    window.footRight:SetPoint("BOTTOMRIGHT", -LEFT - 4, 14)

    window:SetScript("OnShow", function() refreshWindow() end)
  end

  -------------------------------------------------------------------------
  -- Filling it in
  -------------------------------------------------------------------------
  local function refreshSummary()
    local s = window.summary
    local total, count, timedJumps, seconds = 0, 0, 0, 0
    for _, e in pairs(db.chars) do
      total, count = total + (e.jumps or 0), count + 1
      if e.seconds then timedJumps, seconds = timedJumps + (e.timedJumps or 0), seconds + e.seconds end
    end
    local c = classColor(me.class)
    s.char.label:SetText(me.name)
    if c then s.char.label:SetTextColor(c.r, c.g, c.b) else s.char.label:SetTextColor(1, 0.82, 0) end
    s.char.value:SetText(commas(me.jumps))
    s.session.value:SetText(commas(sessionJumps))
    s.session.note:SetText(sessionStart and rateText(sessionJumps, GetTime() - sessionStart) or "")
    s.perfect.value:SetText(commas(me.perfectHops or 0))
    s.perfect.note:SetText(format("best streak %d", me.bestStreak or 0))
    s.account.label:SetText("Account, " .. plural(count, "character", "characters"))
    s.account.value:SetText(commas(total))
    s.account.note:SetText(rateText(timedJumps, seconds))
  end

  local function refreshOptions()
    window.lockBox:SetChecked(db.counter.locked and true or false)
    window.showBox:SetChecked(not db.counter.hidden)
    window.shareBox:SetChecked(sharing())
    window.debugBox:SetChecked(debugging)
    local mode = db.counter.location or "login"
    for key, b in pairs(window.locationButtons) do b:SetEnabled(key ~= mode) end
  end

  refreshWindow = function()
    if not (window and window:IsShown()) then return end
    local tab = window.tab
    for key, view in pairs(window.views) do view:SetShown(key == tab) end
    for key, b in pairs(window.tabs) do
      b.selected = key == tab
      b.line:SetShown(b.selected)
      if b.selected then b.label:SetTextColor(1, 0.82, 0) else b.label:SetTextColor(0.75, 0.75, 0.75) end
    end
    refreshSummary()
    local count = ""
    local t = tables[tab]
    if t then
      t.items, count = items[tab]()
      sortItems(t)
      drawTable(t)
    else
      refreshOptions()
    end
    if tab == "players" then
      for key, b in pairs(window.filters) do b:SetEnabled(key ~= window.filter) end
    elseif tab == "places" then
      for key, b in pairs(window.scopeButtons) do b:SetEnabled(key ~= window.placesScope) end
      tables.places.empty:SetText(search.places ~= "" and "No places match." or "No jumps counted here yet.")
    end
    window.footLeft:SetText(count)
    window.footRight:SetText(FOOT[tab])
  end

  toggleWindow = function()
    if not window then build() end
    if window:IsShown() then window:Hide() else window:Show() end
  end
end

---------------------------------------------------------------------------
-- Commands
---------------------------------------------------------------------------
local HELP = {
  "/hop  -  open or close the window with every character's jumps",
  "/hop show  /  /hop hide  -  show or hide the on-screen counter",
  "/hop lock  /  /hop unlock  -  stop or allow dragging the counter",
  "/hop compare <name>  -  ask another Hopscotch player for their jumps",
  "/hop debug  -  print who the game says you are, then each jump press and shared message, until switched off",
}

-- Debug is saved for the account: it stays on over a /reload, so it can show
-- what happens while the addon loads, until it is switched off again.
function switchDebug(on)
  debugging = on and true or false
  db.debug = debugging
  if window then window.debugBox:SetChecked(debugging) end
  say("debug %s.", debugging and "on" or "off")
  if debugging then
    -- What the game says about this character, to check names and IDs.
    local first, surname, name, realm, guid = whoAmI()
    say("the game says you are %s: first name %s, surname %s, realm %s, ID %s.", name, first,
        surname or "(none)", realm ~= "" and realm or "(blank)", guid or "(not given)")
  end
end

SLASH_HOPSCOTCH1 = "/hop"
SLASH_HOPSCOTCH2 = "/hopscotch"
SlashCmdList.HOPSCOTCH = function(msg)
  if not (db and me and counter) then
    say("didn't finish loading. Try /reload, and check for errors.")
    return
  end
  local word, rest = strtrim(msg or ""):match("^(%S*)%s*(.-)$")
  word = word:lower()
  if word == "compare" then
    compare(rest)
  elseif word == "" then
    toggleWindow()
  elseif word == "show" or word == "hide" then
    setCounterShown(word == "show")
  elseif word == "lock" or word == "unlock" then
    setLocked(word == "lock")
    say(word == "lock" and "counter locked." or "counter unlocked. Drag it anywhere.")
  elseif word == "debug" then
    switchDebug(not debugging)
  elseif word == "help" then
    for _, line in ipairs(HELP) do say(line) end
  else
    say("no command called %s. Type /hop help for commands.", word)
  end
end

---------------------------------------------------------------------------
-- Startup
---------------------------------------------------------------------------
local SHARE_DELAY = 10  -- seconds after login before telling guild and group

local events = CreateFrame("Frame")
for _, e in ipairs({ "ADDON_LOADED", "PLAYER_LOGIN", "CHAT_MSG_ADDON", "GROUP_ROSTER_UPDATE",
                     "ZONE_CHANGED_NEW_AREA", "PLAYER_ENTERING_WORLD", "PLAYER_LOGOUT" }) do
  pcall(events.RegisterEvent, events, e)
end
events:SetScript("OnEvent", function(self, event, arg1, ...)
  if event == "CHAT_MSG_ADDON" then
    if db and me then onAddonMessage(arg1, ...) end
  elseif event == "GROUP_ROSTER_UPDATE" then
    if db and me then onGroupChanged() end
  elseif event == "PLAYER_LOGOUT" then
    if db and me then addTime() end
  elseif event == "ZONE_CHANGED_NEW_AREA" or event == "PLAYER_ENTERING_WORLD" then
    if db and me then onZoneChanged() end
  elseif event == "ADDON_LOADED" and arg1 == ADDON then
    HopscotchDB = HopscotchDB or {}
    db = HopscotchDB
    db.chars = db.chars or {}
    db.counter = db.counter or {}
    db.players = db.players or {}
    db.runs = db.runs or {}
    db.dungeons = db.dungeons or {}
    db.window = type(db.window) == "table" and db.window or {}
    db.window.sort = type(db.window.sort) == "table" and db.window.sort or {}
    db.debug = db.debug == true   -- saved, so it is still on after a /reload
    debugging = db.debug
    forgetOldPlayers()
  elseif event == "PLAYER_LOGIN" then
    local first, _, name, realm, guid = whoAmI()
    local class = str(select(2, UnitClass("player")))
    myGUID = guid
    myKey = charKey(name, realm)
    -- By ID, or by name and realm if the game won't give one.
    local key = guid or myKey
    me = db.chars[key] or { jumps = 0 }
    me.jumps = me.jumps or 0
    db.chars[key] = me
    if guid then claimOldEntries(me, first, name, realm, class) end
    me.name, me.realm = name, realm
    me.class = class or me.class
    me.zones = me.zones or {}
    me.zoneSeconds = me.zoneSeconds or {}
    me.zoneBest = me.zoneBest or {}
    tidyPlayers()
    if debugging then say("debug is on. /hop debug or the window's Options tab switches it off.") end
    sessionStart, lastTick = GetTime(), GetTime()

    -- Where we are, and whether a saved dungeon run continues or is over.
    zone = GetRealZoneText()
    checkRun()
    C_Timer.After(ZONE_CHECK_EVERY, zoneLoop)

    buildCounter()
    local hooked = pcall(hooksecurefunc, "JumpOrAscendStart", onPress)
    pcall(hooksecurefunc, "AscendStop", onRelease)
    if hooked then
      self:SetScript("OnUpdate", onUpdate)
    else
      say("can't see jumps in this game version, so nothing will be counted.")
    end

    if C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix then
      C_ChatInfo.RegisterAddonMessagePrefix(PREFIX)
      C_Timer.After(SHARE_DELAY, startSharing)
    end
  end
end)

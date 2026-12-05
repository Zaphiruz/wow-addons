-- Shipshape: a small window that lists the buffs your group is missing and
-- the items you still have to use (weapon oil, elixirs), one row each. A
-- click casts the buff on the next person who needs it, or uses the item.
-- Every setting is on the page in Options > AddOns.
local ADDON = ...

local db, cdb               -- ShipshapeDB (the account), ShipshapeCharDB (this character)
local category, panel
local debugging = false
local switchDebug           -- switches debug on or off, from /shipshape debug or the settings page

local function say(fmt, ...) print("|cff8fd18fShipshape|r: " .. format(fmt, ...)) end
local function dbg(fmt, ...) if debugging then say("|cff999999" .. fmt .. "|r", ...) end end

-- Forever hides some values from addons at restricted moments ("secret
-- values"). They can't be compared or used as keys, so anything that might
-- be one is checked first. Classic Era has no issecretvalue.
local function isSecret(v) return issecretvalue ~= nil and issecretvalue(v) end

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

---------------------------------------------------------------------------
-- The buffs each class can give
---------------------------------------------------------------------------
-- ids are every rank's spell number in Classic Era, lowest first; name is
-- the English name, tried when none of the numbers is known (Forever may
-- number its spells differently). groupIds / groupName are the version that
-- buffs a whole party, cast with a right click. self marks a buff only for
-- you. skip lists classes that have no use for it.
local CLASS_BUFFS = {
  PRIEST = {
    { key = "fort", name = "Power Word: Fortitude", ids = { 1243, 1244, 1245, 2791, 10937, 10938 },
      groupName = "Prayer of Fortitude", groupIds = { 21562, 21564 } },
    { key = "spirit", name = "Divine Spirit", ids = { 14752, 14818, 14819, 27841 },
      groupName = "Prayer of Spirit", groupIds = { 27681 }, skip = { WARRIOR = true, ROGUE = true } },
    { key = "shadow", name = "Shadow Protection", ids = { 976, 10957, 10958 },
      groupName = "Prayer of Shadow Protection", groupIds = { 27683 } },
    { key = "fear", name = "Fear Ward", ids = { 6346 } },
    { key = "inner", name = "Inner Fire", ids = { 588, 7128, 602, 1006, 10951, 10952 }, self = true },
    { key = "touch", name = "Touch of Weakness", ids = { 2652, 19261, 19262, 19264, 19265, 19266 }, self = true },
  },
}
local classBuffs = {}       -- this character's list from the table above
local className = ""        -- the class as the game writes it ("Priest")

local MAX_ITEMS = 8
local MAIN_HAND = 16        -- the inventory slot of the main hand weapon

---------------------------------------------------------------------------
-- Settings
---------------------------------------------------------------------------
local WHERE = { "always", "group", "instance" }
local WHERE_LABEL = { always = "Always", group = "In a group", instance = "In a dungeon or raid" }
local MINUTES = { 0, 1, 2, 3, 5, 10 }
local SIZES = { 0.8, 0.9, 1, 1.1, 1.25, 1.5 }
local DEFAULT_AT = { "CENTER", 300, 60 }

local function minutesLabel(m)
  if m == 0 then return "Never" end
  return m == 1 and "1 minute" or (m .. " minutes")
end
local function sizeLabel(s) return format("%d%%", s * 100 + 0.5) end

local function oneOf(list, v)
  for _, x in ipairs(list) do if x == v then return true end end
  return false
end

local function loadSettings()
  if type(ShipshapeDB) ~= "table" then ShipshapeDB = {} end
  if type(ShipshapeCharDB) ~= "table" then ShipshapeCharDB = {} end
  db, cdb = ShipshapeDB, ShipshapeCharDB
  if not oneOf(WHERE, db.where) then db.where = "always" end
  if not oneOf(MINUTES, db.minutes) then db.minutes = 2 end
  if not oneOf(SIZES, db.scale) then db.scale = 1 end
  if db.hideInFight ~= false then db.hideInFight = true end
  db.pets = db.pets == true
  local at = db.at
  if type(at) ~= "table" or type(at[1]) ~= "string" or type(at[2]) ~= "number" or type(at[3]) ~= "number" then
    db.at = { DEFAULT_AT[1], DEFAULT_AT[2], DEFAULT_AT[3] }
  end
  db.debug = db.debug == true
  debugging = db.debug

  if type(cdb.off) ~= "table" then cdb.off = {} end
  if type(cdb.dungeon) ~= "table" then cdb.dungeon = {} end
  local items, seen = {}, {}
  if type(cdb.items) == "table" then
    for _, it in ipairs(cdb.items) do
      if type(it) == "table" and type(it.id) == "number" and not seen[it.id] and #items < MAX_ITEMS then
        seen[it.id] = true
        items[#items + 1] = { id = it.id, weapon = it.weapon == true, dungeon = it.dungeon ~= false }
      end
    end
  end
  cdb.items = items
end

---------------------------------------------------------------------------
-- What the game knows: spells, items, buffs
---------------------------------------------------------------------------
-- Both games have the C_ versions; the older global names are a fallback.
local function spellName(id)
  if C_Spell and C_Spell.GetSpellName then return C_Spell.GetSpellName(id) end
  if GetSpellInfo then return (GetSpellInfo(id)) end
end
local function spellIcon(id)
  if C_Spell and C_Spell.GetSpellInfo then
    local info = C_Spell.GetSpellInfo(id)
    return info and info.iconID
  end
  if GetSpellInfo then
    local _, _, icon = GetSpellInfo(id)
    return icon
  end
end
-- A spell asked for by name is only found when the player has it.
local function castable(name)
  if C_Spell and C_Spell.GetSpellInfo then
    local info = C_Spell.GetSpellInfo(name)
    if info then return info.name, info.iconID end
  elseif GetSpellInfo then
    local found, _, icon = GetSpellInfo(name)
    return found, icon
  end
end
local function knows(id)
  if C_SpellBook and C_SpellBook.IsSpellKnown then return C_SpellBook.IsSpellKnown(id) end
  if IsPlayerSpell then return IsPlayerSpell(id) end
  if IsSpellKnown then return IsSpellKnown(id) end
  return false
end
-- Whether a spell reaches a unit. When the game can't say, it counts as yes.
local function inRange(name, unit)
  local check = C_Spell and C_Spell.IsSpellInRange
  if not check then return true end
  local ok, reach = pcall(check, name, unit)
  return not (ok and not isSecret(reach) and reach == false)
end

-- The name and icon a set of spell numbers goes by for this player, or nil
-- when they haven't learned it. The highest rank known gives the name.
local function learned(ids, english)
  for i = #ids, 1, -1 do
    local id = ids[i]
    if knows(id) then
      local name = spellName(id)
      if name then return name, spellIcon(id) end
    end
  end
  return castable(english)
end

-- A buff of this class as the player has it: { name, icon, group }, or nil.
local function resolve(buff)
  local name, icon = learned(buff.ids, buff.name)
  if not name then return nil end
  local group
  if buff.groupIds then
    group = learned(buff.groupIds, buff.groupName)
    if group == name then group = nil end
  end
  return { name = name, icon = icon, group = group }
end

-- The name to show for a buff that isn't learned.
local function gameName(buff)
  for _, id in ipairs(buff.ids) do
    local name = spellName(id)
    if name then return name end
  end
  return buff.name
end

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
-- What using the item casts: its name and number. The buff it leaves goes
-- by those, which isn't always the item's own name.
local function itemSpell(id)
  local get = (C_Item and C_Item.GetItemSpell) or GetItemSpell
  if get then return get(id) end
end
local function itemCount(id)
  local get = (C_Item and C_Item.GetItemCount) or GetItemCount
  return get and get(id) or 0
end
-- The game marks oils and sharpening stones as "item enhancement".
local function forWeapon(id)
  local get = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant
  if not get then return false end
  local _, _, _, _, _, class, sub = get(id)
  return class == 0 and sub == 6
end
local requested = {}
local function requestItem(id)
  if requested[id] then return end
  requested[id] = true
  if C_Item and C_Item.RequestLoadItemDataByID then pcall(C_Item.RequestLoadItemDataByID, id) end
end

-- The buffs on a unit, by name and by spell number: each { left, dur } in
-- seconds, left = math.huge for one that doesn't run out. nil when the game
-- hides them (Forever, in a fight).
local function aurasOf(unit)
  local get = C_UnitAuras and C_UnitAuras.GetAuraDataByIndex
  local byName, byId = {}, {}
  if not get then return byName, byId end
  for i = 1, 40 do
    local ok, a = pcall(get, unit, i, "HELPFUL")
    if not ok or a == nil then break end
    if isSecret(a) then return nil end
    local name, id, dur, ends = a.name, a.spellId, a.duration, a.expirationTime
    if isSecret(name) or isSecret(id) or isSecret(dur) or isSecret(ends) then return nil end
    local entry = { left = math.huge }
    if type(dur) == "number" and dur > 0 and type(ends) == "number" and ends > 0 then
      entry.left, entry.dur = ends - GetTime(), dur
    end
    if type(name) == "string" then byName[name] = entry end
    if type(id) == "number" then byId[id] = entry end
  end
  return byName, byId
end

-- Seconds the main hand's enchant has left, or nil when it has none.
-- Classic Era answers for both hands at once; Forever is asked per slot and
-- answers with a list.
local function weaponLeft()
  if C_Item and C_Item.GetWeaponEnchantInfo then
    local ok, list = pcall(C_Item.GetWeaponEnchantInfo, 0)
    if not ok or type(list) ~= "table" then return nil end
    if list.hasEnchant ~= nil then list = { list } end
    for _, e in ipairs(list) do
      if type(e) == "table" and not isSecret(e.hasEnchant) and e.hasEnchant then
        local ms = e.timeLeft
        return (not isSecret(ms) and type(ms) == "number") and ms / 1000 or math.huge
      end
    end
    return nil
  end
  if GetWeaponEnchantInfo then
    local has, ms = GetWeaponEnchantInfo()
    if has then return type(ms) == "number" and ms / 1000 or math.huge end
  end
end

-- Whether a buff with this much time left should be asked for again. A
-- short buff isn't asked for until its last quarter.
local function runningOut(left, dur)
  if db.minutes <= 0 then return false end
  local limit = db.minutes * 60
  if dur and dur > 0 then limit = math.min(limit, dur / 4) end
  return left < limit
end

local function inDungeon()
  local inside, kind = IsInInstance()
  return inside and (kind == "party" or kind == "raid") or false
end

---------------------------------------------------------------------------
-- The window
---------------------------------------------------------------------------
-- Three frames: the mover (a bar you drag, only there while moving), the
-- holder (which the game itself hides in a fight, if you want that) and the
-- window with the rows. The rows are the game's secure cast buttons, so
-- they and everything they sit in can only be changed outside a fight: in
-- one, the window keeps what it showed when the fight began.
local window, holder, mover
local rows = {}
local watched = {}          -- the units whose buffs matter
local moving = false
local driven = false        -- whether the game is hiding the holder in fights
local shownAs = ""          -- the rows in words, to tell when they change

do
  local WIDTH, ROW = 210, 20
  local NAMES = 3             -- names written on a row before "+N"
  local TIP_NAMES = 10        -- names listed in the tooltip
  local GREY = "|cff999999"

  local function minutesLeft(left) return math.max(1, math.ceil(left / 60)) end

  -- Everyone whose buffs count, you first.
  local function roster()
    local list = { "player" }
    local function add(unit)
      if UnitExists(unit) and not UnitIsUnit(unit, "player") then list[#list + 1] = unit end
    end
    if IsInRaid() then
      for i = 1, 40 do add("raid" .. i) end
      if db.pets then
        add("pet")
        for i = 1, 40 do add("raidpet" .. i) end
      end
    else
      for i = 1, 4 do add("party" .. i) end
      if db.pets then
        add("pet")
        for i = 1, 4 do add("partypet" .. i) end
      end
    end
    return list
  end

  -- The rows there should be right now, top to bottom, or nil when the game
  -- won't say what buffs people have. Each is { title, icon, count, names,
  -- who = { { name, far, left } }, then what a click does: spell, group and
  -- unit, or item and slot }.
  local function wanted()
    local want = {}
    if UnitIsDeadOrGhost("player") then return want end
    if db.where == "group" and not IsInGroup() then return want end
    local dungeon = inDungeon()
    if db.where == "instance" and not dungeon then return want end

    local units, auras = {}, {}
    for _, unit in ipairs(roster()) do
      if unit == "player" or (not UnitIsDeadOrGhost(unit) and UnitIsConnected(unit)) then
        local byName, byId = aurasOf(unit)
        if not byName then return nil end
        units[#units + 1] = unit
        auras[unit] = { byName = byName, byId = byId }
      end
    end
    watched = {}
    for _, unit in ipairs(units) do watched[unit] = true end

    for _, buff in ipairs(classBuffs) do
      local found = not cdb.off[buff.key] and (not cdb.dungeon[buff.key] or dungeon) and resolve(buff)
      if found then
        local who = {}
        for _, unit in ipairs(units) do
          local _, class = UnitClass(unit)
          if (unit == "player" or not buff.self) and not (buff.skip and class and buff.skip[class]) then
            local a = auras[unit]
            local has = a.byName[found.name] or (found.group and a.byName[found.group])
            if not has then
              for _, id in ipairs(buff.ids) do has = has or a.byId[id] end
              for _, id in ipairs(buff.groupIds or {}) do has = has or a.byId[id] end
            end
            if not has or runningOut(has.left, has.dur) then
              who[#who + 1] = { unit = unit, name = unit == "player" and "you" or (UnitName(unit)) or "?",
                                far = unit ~= "player" and not inRange(found.name, unit), left = has and has.left }
            end
          end
        end
        if #who > 0 then
          local target = who[1]
          for _, w in ipairs(who) do
            if not w.far then target = w break end
          end
          local names = {}
          for i = 1, math.min(#who, NAMES) do
            names[i] = who[i].far and (GREY .. who[i].name .. "|r") or who[i].name
          end
          local text = table.concat(names, ", ")
          if #who > NAMES then text = text .. " +" .. (#who - NAMES) end
          want[#want + 1] = { title = found.name, icon = found.icon, names = text, who = who,
                              count = (not buff.self and #units > 1) and tostring(#who) or "",
                              spell = found.name, group = found.group, unit = target.unit, target = target.name }
        end
      end
    end

    local mine = auras.player
    for _, it in ipairs(cdb.items) do
      if not it.dungeon or dungeon then
        local name = itemName(it.id)
        local count = itemCount(it.id)
        if not name then
          requestItem(it.id)
        elseif count > 0 then
          local row = { title = name, icon = itemIcon(it.id), count = "", item = it.id, bags = count }
          if it.weapon then
            if GetInventoryItemID and GetInventoryItemID("player", MAIN_HAND) then
              local left = weaponLeft()
              if not left or runningOut(left) then
                row.names, row.slot = "your weapon", MAIN_HAND
                row.who = { { name = "your weapon", left = left } }
                want[#want + 1] = row
              end
            end
          else
            local cast, id = itemSpell(it.id)
            if cast then
              local has = mine.byName[cast] or (id and mine.byId[id])
              if not has or runningOut(has.left, has.dur) then
                row.names = "you"
                row.who = { { name = "you", left = has and has.left } }
                want[#want + 1] = row
              end
            else
              requestItem(it.id)
            end
          end
        end
      end
    end
    return want
  end

  local function attr(row, key, value)
    if row:GetAttribute(key) ~= value then row:SetAttribute(key, value) end
  end

  -- Put the rows on screen. Only ever called outside a fight.
  local function show(want)
    for i, row in ipairs(rows) do
      local w = want[i]
      if w then
        row.icon:SetTexture(w.icon)
        row.count:SetText(w.count)
        row.names:SetText(w.names)
        row.tip = w
        if w.item then
          attr(row, "*type1", "item")
          attr(row, "*item1", "item:" .. w.item)
          attr(row, "*spell1", nil)
          attr(row, "target-slot", w.slot)
          attr(row, "unit", "player")
          attr(row, "*type2", nil)
          attr(row, "*spell2", nil)
        else
          attr(row, "*type1", "spell")
          attr(row, "*spell1", w.spell)
          attr(row, "*item1", nil)
          attr(row, "target-slot", nil)
          attr(row, "unit", w.unit)
          attr(row, "*type2", w.group and "spell" or nil)
          attr(row, "*spell2", w.group)
        end
        row:Show()
      else
        row.tip = nil
        row:Hide()
      end
    end
    local n = math.min(#want, #rows)
    if n > 0 then
      window:SetHeight(n * ROW + 6)
      window:Show()
    else
      window:Hide()
    end
  end

  -- The rows in words, for debug.
  local function inWords(want)
    if #want == 0 then return "nothing is missing" end
    local t = {}
    for i, w in ipairs(want) do
      t[i] = w.title .. (w.count ~= "" and (" " .. w.count) or "") .. ": " .. w.names:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "")
    end
    return table.concat(t, "; ")
  end

  -- Look again at who is missing what. In a fight nothing may be changed,
  -- so it waits for the fight to end.
  function W.refresh()
    if not window or InCombatLockdown() then return end
    local want = wanted()
    if not want then
      dbg("the game is hiding buffs right now: the window stays as it was")
      return
    end
    show(want)
    -- The first look after login is kept quiet: login prints one line at most.
    local words = inWords(want)
    if words ~= shownAs then
      if shownAs ~= "" then dbg("%s", words) end
      shownAs = words
    end
  end

  -- Many events arrive in a burst (a group buff lands on five people), so a
  -- look is asked for and done once, a moment later.
  local asked = false
  function W.soon()
    if asked then return end
    asked = true
    C_Timer.After(0.1, function()
      asked = false
      W.refresh()
    end)
  end

  -- Nothing tells an addon that someone walked into range or that a buff
  -- got down to its last minutes, so it also looks every few seconds.
  local function tick()
    W.refresh()
    C_Timer.After(3, tick)
  end

  local function showTip(row)
    local w = row.tip
    if not w then return end
    GameTooltip:SetOwner(row, "ANCHOR_RIGHT")
    GameTooltip:SetText(w.title, 1, 1, 1)
    for i = 1, math.min(#w.who, TIP_NAMES) do
      local p = w.who[i]
      local line = p.name
      if p.far then
        line = line .. " (out of range)"
      elseif p.left and p.left ~= math.huge then
        line = line .. format(" (%d min left)", minutesLeft(p.left))
      end
      GameTooltip:AddLine(line, 1, 0.82, 0)
    end
    if #w.who > TIP_NAMES then GameTooltip:AddLine(format("and %d more", #w.who - TIP_NAMES), 1, 0.82, 0) end
    if w.item then
      GameTooltip:AddLine(format("%d in your bags", w.bags), 0.7, 0.7, 0.7)
      GameTooltip:AddLine(w.slot and "Click: use it on your weapon" or "Click: use it", 0.5, 0.9, 0.5)
    else
      GameTooltip:AddLine("Click: cast on " .. w.target, 0.5, 0.9, 0.5)
      if w.group then GameTooltip:AddLine("Right-click: " .. w.group, 0.5, 0.9, 0.5) end
    end
    GameTooltip:Show()
  end
  local function hideTip(row)
    if GameTooltip:IsOwned(row) then GameTooltip:Hide() end
  end

  -- Let the game hide the holder in a fight, or stop it doing so.
  function W.applyDriver()
    if not holder or InCombatLockdown() then return end
    if db.hideInFight and not driven then
      RegisterStateDriver(holder, "visibility", "[combat] hide; show")
      driven = true
    elseif not db.hideInFight and driven then
      UnregisterStateDriver(holder, "visibility")
      driven = false
      holder:Show()
    end
  end

  function W.applyScale()
    if not holder or InCombatLockdown() then return end
    if holder:GetScale() ~= db.scale then holder:SetScale(db.scale) end
  end

  local function stopMoving()
    if not moving then return end
    moving = false
    mover:EnableMouse(false)
    mover:Hide()
    if panel then panel.move:SetText("Move the window") end
  end

  -- Start or stop moving the window. Returns whether it is being moved.
  function W.move()
    if moving then
      stopMoving()
      return false
    end
    if not mover or InCombatLockdown() then
      say("the window can't be moved in a fight.")
      return false
    end
    moving = true
    mover:EnableMouse(true)
    mover:Show()
    if panel then panel.move:SetText("Done moving") end
    return true
  end
  -- The game tells addons a fight is starting just before it locks the
  -- frames: the last chance to end a move and bring the rows up to date.
  on("PLAYER_REGEN_DISABLED", function()
    stopMoving()
    W.refresh()
  end)

  function W.build()
    if window or InCombatLockdown() then return end
    mover = CreateFrame("Frame", "ShipshapeMover", UIParent)
    mover:SetSize(WIDTH, 16)
    mover:SetPoint(db.at[1], UIParent, db.at[1], db.at[2], db.at[3])
    mover:SetFrameStrata("HIGH")
    mover:SetMovable(true)
    mover:SetClampedToScreen(true)
    mover:RegisterForDrag("LeftButton")
    local bar = mover:CreateTexture(nil, "BACKGROUND")
    bar:SetAllPoints()
    bar:SetColorTexture(0.2, 0.6, 0.2, 0.9)
    local label = mover:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    label:SetPoint("CENTER")
    label:SetText("Shipshape: drag me")
    mover:SetScript("OnDragStart", function(self)
      if not InCombatLockdown() then self:StartMoving() end
    end)
    mover:SetScript("OnDragStop", function(self)
      self:StopMovingOrSizing()
      local point, _, _, x, y = self:GetPoint()
      db.at = { point, x, y }
    end)
    mover:EnableMouse(false)
    mover:Hide()

    holder = CreateFrame("Frame", "ShipshapeHolder", UIParent)
    holder:SetSize(WIDTH, ROW)
    holder:SetPoint("TOPLEFT", mover, "BOTTOMLEFT", 0, -2)
    holder:SetScale(db.scale)

    window = CreateFrame("Frame", "ShipshapeWindow", holder)
    window:SetPoint("TOPLEFT", holder, "TOPLEFT", 0, 0)
    window:SetSize(WIDTH, ROW + 6)
    local back = window:CreateTexture(nil, "BACKGROUND")
    back:SetAllPoints()
    back:SetColorTexture(0, 0, 0, 0.55)
    window:Hide()

    for i = 1, #classBuffs + MAX_ITEMS do
      local row = CreateFrame("Button", "ShipshapeRow" .. i, window, "SecureActionButtonTemplate")
      row:SetSize(WIDTH - 6, ROW - 2)
      row:SetPoint("TOPLEFT", window, "TOPLEFT", 3, -3 - (i - 1) * ROW)
      -- Whether the press or the release casts is the player's own setting,
      -- so the button takes both and the game acts on one of them.
      row:RegisterForClicks("AnyUp", "AnyDown")
      row:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
      row.icon = row:CreateTexture(nil, "ARTWORK")
      row.icon:SetSize(ROW - 4, ROW - 4)
      row.icon:SetPoint("LEFT", 1, 0)
      row.count = row:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
      row.count:SetPoint("LEFT", row.icon, "RIGHT", 3, 0)
      row.count:SetWidth(16)
      row.count:SetJustifyH("CENTER")
      row.names = row:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
      row.names:SetPoint("LEFT", row.count, "RIGHT", 3, 0)
      row.names:SetPoint("RIGHT", row, "RIGHT", -2, 0)
      row.names:SetJustifyH("LEFT")
      row.names:SetWordWrap(false)
      row:SetScript("OnEnter", showTip)
      row:SetScript("OnLeave", hideTip)
      row:Hide()
      rows[i] = row
    end
    window.rows = rows
    C_Timer.After(3, tick)
  end

  -- Everything that had to wait for a fight to end.
  function W.settle()
    W.build()
    W.applyDriver()
    W.applyScale()
    W.refresh()
  end

  on("PLAYER_REGEN_ENABLED", W.settle)
  on("UNIT_AURA", function(unit)
    if watched[unit] then W.soon() end
  end)
  on("UNIT_INVENTORY_CHANGED", function(unit)
    if unit == "player" then W.soon() end
  end)
  on("GET_ITEM_INFO_RECEIVED", function(id)
    for _, it in ipairs(cdb.items) do
      if it.id == id then
        W.soon()
        if panel and panel:IsShown() then W.refreshPanel() end
        return
      end
    end
  end)
  for _, event in ipairs({ "GROUP_ROSTER_UPDATE", "PLAYER_ENTERING_WORLD", "ZONE_CHANGED_NEW_AREA", "SPELLS_CHANGED",
                           "UNIT_PET", "UNIT_CONNECTION", "PLAYER_DEAD", "PLAYER_ALIVE", "PLAYER_UNGHOST",
                           "BAG_UPDATE_DELAYED", "PLAYER_EQUIPMENT_CHANGED" }) do
    on(event, function() W.soon() end)
  end
end

-- A setting changed: apply it now, or say that it waits for the fight.
local function changed()
  if InCombatLockdown() then
    say("that takes effect when the fight ends.")
    return
  end
  W.settle()
end

---------------------------------------------------------------------------
-- Your items
---------------------------------------------------------------------------
local function itemText(id, link) return link or ("[" .. (itemName(id) or ("item " .. id)) .. "]") end

-- Add an item to this character's list. Returns what to tell the player.
local function addItem(id, link)
  for _, it in ipairs(cdb.items) do
    if it.id == id then return format("%s is already on your list.", itemText(id, link)) end
  end
  if #cdb.items >= MAX_ITEMS then return format("the list holds %d items. Remove one first.", MAX_ITEMS) end
  if not itemName(id) then
    requestItem(id)
    return "the game doesn't know that item yet. Try again in a moment."
  end
  if not itemSpell(id) then return format("%s can't be used, so there is nothing to ask for.", itemText(id, link)) end
  local weapon = forWeapon(id)
  cdb.items[#cdb.items + 1] = { id = id, weapon = weapon, dungeon = true }
  local msg = format("added %s. %s asked for in a dungeon or raid; the settings page changes that.", itemText(id, link),
    weapon and "It goes on your weapon, and is" or "It is")
  if InCombatLockdown() then msg = msg .. " It shows up when the fight ends." end
  W.settle()
  if panel and panel:IsShown() then W.refreshPanel() end
  return msg
end

local function removeItem(id, link)
  for i, it in ipairs(cdb.items) do
    if it.id == id then
      tremove(cdb.items, i)
      W.settle()
      if panel and panel:IsShown() then W.refreshPanel() end
      return format("removed %s.", itemText(id, link))
    end
  end
  return format("%s isn't on your list.", itemText(id, link))
end

---------------------------------------------------------------------------
-- Settings page (Options > AddOns > Shipshape)
---------------------------------------------------------------------------
-- The dropdowns are Shipshape's own: one menu frame, filled for whichever
-- button opened it. Blizzard's dropdown templates differ between the games.
local GOLD = "|cffffd100"
local buildPanel

do
  local WIDTH = 600
  local MENU_WIDTH, MENU_LINE, MENU_ITEMS = 180, 18, 8
  local LINE, ITEM_LINE = 24, 22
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

  local function words(parent, text, x, y, font)
    local s = parent:CreateFontString(nil, "ARTWORK", font or "GameFontHighlight")
    s:SetPoint("TOPLEFT", x, y)
    s:SetText(text)
    return s
  end

  -- A tick box with its words (kept as box.label); click(checked) runs when
  -- it is clicked.
  local function tick(parent, text, x, y, click, small)
    local box = CreateFrame("CheckButton", nil, parent, "UICheckButtonTemplate")
    box:SetPoint("TOPLEFT", x, y)
    if small then box:SetSize(22, 22) end
    box:SetScript("OnClick", function(self) click(self:GetChecked() and true or false) end)
    box.label = parent:CreateFontString(nil, "ARTWORK", small and "GameFontHighlightSmall" or "GameFontHighlight")
    box.label:SetPoint("LEFT", box, "RIGHT", 2, 0)
    box.label:SetText(text)
    return box
  end

  local function button(parent, text, width, click)
    local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
    b:SetSize(width, 22)
    b:SetText(text)
    b:SetScript("OnClick", click)
    return b
  end

  function W.refreshPanel()
    if not panel then return end
    for _, buff in ipairs(classBuffs) do
      panel.buffs[buff.key]:SetChecked(not cdb.off[buff.key])
      panel.dungeon[buff.key]:SetChecked(cdb.dungeon[buff.key] == true)
      local found = resolve(buff)
      panel.buffs[buff.key].label:SetText(found and found.name or (gameName(buff) .. " |cff999999(not learned)|r"))
    end
    for i, row in ipairs(panel.items) do
      local it = cdb.items[i]
      if it then
        if not itemName(it.id) then requestItem(it.id) end
        row.icon:SetTexture(itemIcon(it.id))
        row.name:SetText(itemName(it.id) or ("Item " .. it.id))
        row.weapon:SetChecked(it.weapon)
        row.dungeon:SetChecked(it.dungeon)
        row.frame:Show()
      else
        row.frame:Hide()
      end
    end
    panel.where:SetText(WHERE_LABEL[db.where])
    panel.minutes:SetText(minutesLabel(db.minutes))
    panel.size:SetText(sizeLabel(db.scale))
    panel.fight:SetChecked(db.hideInFight)
    panel.pets:SetChecked(db.pets)
    panel.move:SetText(moving and "Done moving" or "Move the window")
    panel.debug:SetChecked(debugging)
  end

  -- The item on the mouse goes on the list.
  local function takeCursor()
    local kind, id, link = GetCursorInfo()
    if kind ~= "item" or type(id) ~= "number" then
      say("pick up an item from your bags first, then click here with it.")
      return
    end
    ClearCursor()
    say("%s", addItem(id, link))
    W.refreshPanel()
  end

  function buildPanel()
    panel = CreateFrame("Frame")
    panel.name = "Shipshape"
    local title = panel:CreateFontString(nil, "ARTWORK", "GameFontNormalLarge")
    title:SetPoint("TOPLEFT", 16, -16)
    title:SetText("Shipshape")

    -- Your buffs: a tick box each, and whether it waits for a dungeon.
    heading(panel, "Buffs to keep up", -44)
    panel.buffs, panel.dungeon = {}, {}
    for i, buff in ipairs(classBuffs) do
      local y = -60 - (i - 1) * LINE
      panel.buffs[buff.key] = tick(panel, buff.name, 14, y, function(v)
        cdb.off[buff.key] = (not v) or nil
        changed()
      end)
      panel.dungeon[buff.key] = tick(panel, "only in a dungeon or raid", 330, y - 2, function(v)
        cdb.dungeon[buff.key] = v or nil
        changed()
      end, true)
    end
    panel.none = words(panel, format("Shipshape has no buffs for a %s yet: priests came first, and other classes follow. "
      .. "The items below work for every class.", className), 20, -64, "GameFontDisable")
    panel.none:SetWidth(WIDTH - 40)
    panel.none:SetJustifyH("LEFT")
    panel.none:SetShown(#classBuffs == 0)

    -- Your items.
    heading(panel, "Items to use yourself (weapon oil, elixirs)", -212)
    panel.drop = button(panel, "Add the item on your mouse", 200, takeCursor)
    panel.drop:SetPoint("TOPLEFT", 330, -206)
    panel.drop:SetScript("OnReceiveDrag", takeCursor)
    panel.items = {}
    for i = 1, MAX_ITEMS do
      local frame = CreateFrame("Frame", nil, panel)
      frame:SetSize(WIDTH - 20, ITEM_LINE)
      frame:SetPoint("TOPLEFT", 14, -232 - (i - 1) * ITEM_LINE)
      local row = { frame = frame }
      row.icon = frame:CreateTexture(nil, "ARTWORK")
      row.icon:SetSize(18, 18)
      row.icon:SetPoint("LEFT", 6, 0)
      row.name = frame:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
      row.name:SetPoint("LEFT", row.icon, "RIGHT", 6, 0)
      row.name:SetWidth(180)
      row.name:SetJustifyH("LEFT")
      row.name:SetWordWrap(false)
      row.weapon = tick(frame, "on my weapon", 214, 0, function(v)
        local it = cdb.items[i]
        if it then it.weapon = v end
        changed()
      end, true)
      row.dungeon = tick(frame, "only in a dungeon or raid", 316, 0, function(v)
        local it = cdb.items[i]
        if it then it.dungeon = v end
        changed()
      end, true)
      row.remove = button(frame, "Remove", 70, function()
        local it = cdb.items[i]
        if it then say("%s", removeItem(it.id)) end
        W.refreshPanel()
      end)
      row.remove:SetPoint("RIGHT", frame, "RIGHT", -4, 0)
      frame:Hide()
      panel.items[i] = row
    end

    -- The window.
    heading(panel, "The window", -416)
    words(panel, "Show it", 20, -440)
    panel.where = dropdown(panel, 160)
    panel.where:SetPoint("TOPLEFT", 150, -436)
    panel.where:SetScript("OnClick", function(self)
      local choices = {}
      for _, w in ipairs(WHERE) do choices[#choices + 1] = { w, WHERE_LABEL[w] } end
      openMenu(self, choices, db.where, function(w)
        db.where = w
        W.refreshPanel()
        changed()
      end)
    end)
    words(panel, "Ask again under", 20, -466)
    panel.minutes = dropdown(panel, 160)
    panel.minutes:SetPoint("TOPLEFT", 150, -462)
    panel.minutes:SetScript("OnClick", function(self)
      local choices = {}
      for _, m in ipairs(MINUTES) do choices[#choices + 1] = { m, minutesLabel(m) } end
      openMenu(self, choices, db.minutes, function(m)
        db.minutes = m
        W.refreshPanel()
        changed()
      end)
    end)
    words(panel, "Size", 20, -492)
    panel.size = dropdown(panel, 160)
    panel.size:SetPoint("TOPLEFT", 150, -488)
    panel.size:SetScript("OnClick", function(self)
      local choices = {}
      for _, s in ipairs(SIZES) do choices[#choices + 1] = { s, sizeLabel(s) } end
      openMenu(self, choices, db.scale, function(s)
        db.scale = s
        W.refreshPanel()
        changed()
      end)
    end)
    panel.fight = tick(panel, "Hide it in a fight", 340, -432, function(v)
      db.hideInFight = v
      changed()
    end)
    panel.pets = tick(panel, "Count pets", 340, -458, function(v)
      db.pets = v
      changed()
    end)
    panel.move = button(panel, "Move the window", 160, function() W.move() end)
    panel.move:SetPoint("TOPLEFT", 344, -488)

    panel.debug = tick(panel, "Debug messages", 14, -520, function(v) switchDebug(v) end)

    buildMenu()
    panel.menu, panel.catcher = menu, catcher
    panel:SetScript("OnShow", W.refreshPanel)
    panel:SetScript("OnHide", closeMenu)

    if Settings and Settings.RegisterCanvasLayoutCategory then
      category = Settings.RegisterCanvasLayoutCategory(panel, "Shipshape")
      Settings.RegisterAddOnCategory(category)
    end
    W.refreshPanel()
  end
end

---------------------------------------------------------------------------
-- Commands
---------------------------------------------------------------------------
local HELP = {
  "/shipshape  -  open the settings",
  "/shipshape add [item]  -  ask for an item you use yourself (weapon oil, an elixir); with no item, list them",
  "/shipshape remove [item]  -  take an item off the list",
  "/shipshape move  -  move the window, and again when you're done",
  "/shipshape debug  -  print what Shipshape sees and why it holds back",
}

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
on("PLAYER_REGEN_ENABLED", function()
  if settingsWaiting then openSettings() end
end)

-- The item in what was typed: its number, and its link if one was given.
local function typedItem(rest)
  local link = rest:match("|c.-|Hitem:.-|h.-|h|r") or rest:match("|Hitem:.-|h.-|h")
  local id = tonumber(rest:match("item:(%d+)")) or tonumber(rest)
  return id, link
end

local function listItems()
  if #cdb.items == 0 then
    say("no items yet. Type /shipshape add and shift-click an item into the chat line.")
    return
  end
  for _, it in ipairs(cdb.items) do
    say("%s%s%s", itemText(it.id), it.weapon and ", on your weapon" or "", it.dungeon and ", only in a dungeon or raid" or "")
  end
  say("To add another, type /shipshape add and shift-click an item into the chat line.")
end

-- Debug is saved for the account: it stays on over a /reload, until it is
-- switched off again.
function switchDebug(on)
  debugging = on and true or false
  db.debug = debugging
  if panel then panel.debug:SetChecked(debugging) end
  say("debug %s.", debugging and "on" or "off")
  if not debugging then return end
  local found = {}
  for _, buff in ipairs(classBuffs) do
    local r = resolve(buff)
    if r then
      found[#found + 1] = r.name .. (r.group and (" (group: " .. r.group .. ")") or "")
    else
      found[#found + 1] = gameName(buff) .. ": not learned"
    end
  end
  say("%s. Buffs: %s.", className ~= "" and className or "Class unknown", #found > 0 and table.concat(found, "; ") or "none for this class yet")
  local inside, kind = IsInInstance()
  say("Shown %s, %s in a fight. The game says: in an instance %s (%s), in a group %s, in a fight %s.",
    WHERE_LABEL[db.where]:lower(), db.hideInFight and "hidden" or "kept",
    inside and "yes" or "no", tostring(kind), IsInGroup() and "yes" or "no", InCombatLockdown() and "yes" or "no")
  W.refresh()
  say("Now: %s.", shownAs ~= "" and shownAs or "not looked yet")
end

SLASH_SHIPSHAPE1 = "/shipshape"
SlashCmdList.SHIPSHAPE = function(msg)
  if not (db and panel) then
    say("didn't finish loading. Try /reload, and check for errors.")
    return
  end
  msg = strtrim(msg or "")
  local word, rest = msg:match("^(%S*)%s*(.-)$")
  word = word:lower()
  if word == "" then
    openSettings()
  elseif word == "add" or word == "remove" then
    local id, link = typedItem(rest)
    if not id then
      if word == "add" then listItems() else say("type /shipshape remove and shift-click the item into the chat line.") end
    elseif word == "add" then
      say("%s", addItem(id, link))
    else
      say("%s", removeItem(id, link))
    end
  elseif word == "move" then
    if W.move() then say("Drag the green bar where you want the window, then type /shipshape move again.") end
  elseif word == "debug" then
    switchDebug(not debugging)
  elseif word == "help" then
    for _, line in ipairs(HELP) do say("%s", line) end
  else
    say("no command called %s. Type /shipshape help for commands.", word)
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
    local name, class = UnitClass("player")
    className = type(name) == "string" and name or ""
    classBuffs = CLASS_BUFFS[class] or {}
    buildPanel()
    -- After a /reload in a fight the window is made when the fight ends.
    W.settle()
    if debugging then say("debug is on. /shipshape debug or the settings page switches it off.") end
  elseif db and panel then
    -- Some values are hidden on Forever and error when tested, so each
    -- handler runs under pcall: a hidden value is skipped.
    for _, fn in ipairs(HANDLERS[event]) do
      local ok, err = pcall(fn, ...)
      if not ok then dbg("%s: %s", event, tostring(err)) end
    end
  end
end)

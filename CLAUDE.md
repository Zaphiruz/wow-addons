# WoW addons

World of Warcraft Classic Era addons (Bushel, Downcast, Gander, GanderData, Hattip, Hawker, Hitched, Hopscotch, Huzzah, Pantry, Plunder, Shipshape, Storied, Tuppence), released to
CurseForge and GitHub from this one repository. The README covers the layout
and release commands for people; this file is how we work on it.

## The game

- Classic Era, client 1.15.9, `## Interface: 11509`. Installed at
  `D:\Battle.net\Games\World of Warcraft\_classic_era_`.
- Each `mods/classic/<Addon>` folder is junction-linked into the game's
  `Interface\AddOns`, so edits and newly linked addons show up after `/reload`.
  Remove a link with `cmd /c rmdir <link>`, never `Remove-Item` (it can delete
  the files the link points to).
- In-game errors are caught by BugGrabber/BugSack and saved to
  `WTF\Account\<account>\SavedVariables\!BugGrabber.lua` after `/reload` or logout.
- Look up Blizzard's own UI code in the `classic_era` branch of
  https://github.com/Gethe/wow-ui-source before relying on an event, function
  or template. Names differ from retail, and a wrong one can break loading.
- Item and spell numbers come from Wowhead, which has a section for each game:
  `wowhead.com/classic/...` and `wowhead.com/forever/...` (Forever's own items
  are numbered 24xxxx to 28xxxx). It refuses `curl` (403): open a page in the
  browser and read it there. A list page holds its rows in `listviewitems`,
  and `nether.wowhead.com/<game>/tooltip/item/<id>` gives one item's tooltip.

### Forever

- World of Warcraft: Forever is a separate client at
  `D:\Battle.net\Games\World of Warcraft\_forever_`, version 1.60.1,
  `## Interface: 16001`. Its UI is built on modern retail code (12.1), so check
  APIs against the `forever` branch of wow-ui-source, not `classic_era`.
- Bushel, Gander, GanderData, Hattip, Hawker, Hitched, Hopscotch, Huzzah, Pantry, Plunder, Shipshape, Storied and Tuppence support both games from one folder:
  `## Interface: 11509, 16001`. Downcast is Classic Era only.
- On Forever the CurseForge app installs the released addons as real folders
  (it replaced the junctions), so the game there runs the last release, not
  your edits. Check with `Get-Item <folder>`: `LinkType` is empty for a real
  folder. An addon that isn't on CurseForge yet can still be junction-linked.
- Differences that matter so far: chat is `C_ChatInfo.SendChatMessage` (no
  global `SendChatMessage`), and addon chat started from a macro is blocked
  during instance encounters. Prefer the modern name and fall back to the
  Classic one: `(C_ChatInfo and C_ChatInfo.SendChatMessage) or SendChatMessage`.
- On Forever a name after an emote aims it at a player standing nearby, without
  targeting them: `/thank First Surname` (first name, a space, the surname)
  gave "You thank First Surname." (seen in game, 3 Dec 2026). That is what
  `C_ChatInfo.PerformEmote(token, name)` gets from the chat box, and Hattip
  passes the name that way on Forever. Not tried: a player out of sight, and
  whether Classic Era does the same for a player nearby (the note under
  "Classic Era behaviour" says a name is ignored there).
- An emote with a name the game can't place near you goes to nobody:
  `/thank` at a player who isn't nearby gave "You thank everyone around you."
  (seen in game, 5 Dec 2026). That came from Hattip at sign-in. The cause is
  inferred, not seen with debug on: `UNIT_AURA` lists the buffs you already
  have in `addedAuras` after a loading screen. Hattip 0.1.1 skips buffs
  listed while the world loads and buffs with part of their time gone.
- Forever has no `CombatLogGetCurrentEventInfo`: addons can't read the combat
  log. The `PARTY_KILL` event (attacker and victim GUIDs) works in both games.
- Forever adds "secret values": some API results can't be read by addons in
  restricted moments. Check a function's documentation for `Secret*` flags
  before using its results.
- For mobs, Forever sends `UnitDefenseSkill` (level x 5) and `UnitAttackSpeed`.
  `UnitArmor`, `UnitResistance`, `UnitDamage` and `UnitAttackPower` return 0
  for them (tested on 1.60.1). Zero means "not sent", not a real zero.
- In a dungeon fight on Forever (Blackfathom Deeps trash, 1.60.1), the
  `UNIT_SPELLCAST_*` events fire for nameplate units but the mob's name, GUID
  and the spell ID are all secret, and so is the `C_LossOfControl` data for a
  disarm on the player. In the open world (The Barrens) the mob's name and
  GUID are readable during the fight, but the spell ID is still secret. So an
  addon can't learn what any mob casts on Forever, in or out of a dungeon.
- Forever's Combat Log chat tab is fed by `COMBAT_LOG_MESSAGE`, whose text is
  a `|K`-protected string (from Blizzard's source, not tested): it draws on
  screen but code can't read what it says.
- The combat log *file* on Forever is complete, even in a dungeon: `/combatlog`
  writes `Logs\WoWCombatLog-<date>.txt` with mob GUIDs, names, spell IDs and
  spell names (seen in Blackfathom Deeps). The game writes it in batches
  about five minutes apart (seen twice); until then the file is 0 bytes, and
  neither `/reload` nor switching logging off forces a write. Addons can't read it; a script outside the game
  can. `LoggingCombat(true)` from `/run` switched it on in a dungeon without
  an error, and Gander 0.8.0 switches it on from `PLAYER_ENTERING_WORLD` when
  entering a dungeon (seen working in game), so no key press is needed.
- Forever character names can have a surname ("Elicia Antikleia"), and the
  sender of an addon message is written that way. Don't spot yourself by
  comparing names: use the GUID, or for your own addon messages coming back,
  the text you just sent.
- Addon messages can go to a custom chat channel on Forever:
  `C_ChatInfo.SendAddonMessage(prefix, text, "CHANNEL", GetChannelName(name))`
  returned 0 (Success) in game. Gander joins its channel with
  `JoinTemporaryChannel`. Untested on Classic Era.
- Don't remember a window as open from its event. Plunder kept "the mail
  window is open" from `MAIL_SHOW` until `MAIL_CLOSED`, and on Forever it
  still said so with no mailbox open (seen in game, 6 Dec 2026; which of the
  two events misbehaved isn't known). Ask the game at the moment it matters:
  `C_PlayerInteractionManager.IsInteractingWithNpcOfType(Enum.PlayerInteractionType.MailInfo)`
  (also `Merchant`, `Banker`, `Auctioneer`; in both games' documentation,
  not yet seen in game). Blizzard's own windows open and close from
  `PLAYER_INTERACTION_MANAGER_FRAME_SHOW` and `_HIDE` in both games.
- The boss-fight check is `C_InstanceEncounter.IsEncounterInProgress` on
  Forever and the global `IsEncounterInProgress` on Classic Era.

## How we build a change

1. **Agree on it first.** Ask what the player wants to see or do, then describe
   the change back (with a quick mockup for anything on screen) and wait for a
   yes before writing code. Mark guesses as guesses.
2. **Tests first.** Each addon has mock-game tests in
   `mods/classic/tests/<addon>/run_tests.py`: the real addon Lua runs against a
   small fake WoW API through Python `lupa` (Lua 5.1). Write the scenario, see it
   fail, then write the addon code.
3. **Run everything:** `python mods/classic/tools/run_tests.py` (or one addon by
   name). Needs `pip install lupa pyyaml pillow`; a venv in `$TEMP/luaenv` has them.
4. **Test in game.** The mock can't show timing, taint or how the client really
   behaves. After `/reload`, the player tries it. Anything uncertain gets a
   `/<cmd> debug` that prints what the addon sees, so the player can send it.
5. **Fix bugs from the cause.** Read the full error, trace it in Blizzard's
   source, add a test that fails for that reason, then fix it.

Mock widgets answer any missing field with a no-op function, which is truthy.
Give the mock a real starting value for every field the addon reads
(`moving = false`, `checked = false`), or the test passes for the wrong reason.

## Addon code rules

### Never assign the game's globals

Addon code must never assign to a global the game owns, even with the same
value. This includes `StaticPopupDialogs = StaticPopupDialogs or {}`,
`UISpecialFrames = ...` and `SlashCmdList = ...`. The assignment taints the
global, and then Blizzard's own protected code that reads it is blocked and
blamed on the addon. This caused ADDON_ACTION_FORBIDDEN on bind-on-use
confirmations (`ConfirmBindOnUse`) and Logout in Downcast and Hawker 0.2.0.

- Adding a key is fine: `StaticPopupDialogs.MYADDON_X = {...}`,
  `SlashCmdList.MYADDON = fn`, `tinsert(UISpecialFrames, "MyFrame")`.
- Every global the addon creates starts with the addon's name, such as
  `DowncastEditor` or `SLASH_HAWKER1`. Keep everything else `local`.
- Each addon's tests load `mods/classic/tests/guard_globals.lua` after the mock,
  which makes reassigning a guarded global fail the tests. When an addon starts
  using another game global, add it to that file's list.

### Other rules

- Register events with `pcall`. An unknown event name throws and stops the
  whole addon loading (`LEARNED_SPELL_IN_TAB` doesn't exist in 1.15.9).
- If loading failed, the slash command says so ("didn't finish loading")
  instead of doing nothing.
- Saved data: `<Addon>DB` is shared by the account, `<Addon>CharDB` is per
  character. Migrate old shapes on load instead of dropping them.
- Nothing that changes action bars or secure frames runs in combat. Defer it
  until `PLAYER_REGEN_ENABLED` and tell the player it's waiting.
- The same goes for opening the settings window: `Settings.OpenToCategory`
  calls the protected `C_SettingsUtil.OpenSettingsPanel` in both games, and in
  combat it does nothing but log ADDON_ACTION_BLOCKED against the addon
  (`pcall` doesn't catch that). Check `InCombatLockdown()` first.
- `/<cmd> help` lists every command. An unknown word says so and points to help.
- Debug is one saved switch per addon: `<Addon>DB.debug`, off unless it is
  exactly `true`. `/<cmd> debug` and the "Debug messages" box on the addon's
  page in Options > AddOns both call the addon's `switchDebug`, so the box and
  the command always agree. It stays on over `/reload`; login says "debug is
  on" in one line and prints nothing else. Hopscotch's box is on its window's
  Options tab.
- Bushel, Downcast and Hawker make their settings page under `pcall`: the
  page is an extra, and `/<cmd> debug` says why if it couldn't be made.
- Chat lines are capped at 255 characters; refuse longer ones when they're added.
- Lua 5.1 allows 200 local variables in one function, and a file's top level
  is one function. Over that, the file doesn't load at all ("main function
  has more than 200 local variables"). Gander.lua has about 171 at its fullest
  point, so put a new section's locals inside `do ... end` and declare only
  what the rest of the file calls outside it, as "Sending to the database"
  and the bestiary do.
- A page under an addon's settings page (`Settings.RegisterCanvasLayoutSubcategory`)
  is shown by the settings window when it is picked and hidden when another
  is (from Blizzard's source, both games). Hide it when it is made and fill
  it from `OnShow`, as Shipshape's category pages do.
- A template's own scripts are replaced by `SetScript`. `SearchBoxTemplate`
  (in both games) shows its grey hint and clear button from `OnTextChanged`,
  so add to it with `HookScript`. The bestiary's dropdowns are Gander's own
  frames: Blizzard's dropdown templates differ between the two games.
- An addon that adds to item or spell tooltips also hooks macros. A macro on
  a bar has a tooltip of its own kind, `Enum.TooltipDataType.Macro` (in both
  games' documentation), so a `TooltipDataProcessor` call for `Item` or
  `Spell` never runs for it (a friend of the player saw no ranks from
  Shipshape on a "#showtooltip Wrath" macro, 12 Dec 2026). What the macro
  shows is in the data's first line: `data.lines[1].tooltipType` (0 an item,
  1 a spell) and `tooltipID`. Those two names are from other public addons,
  not Blizzard's documentation, and not yet seen in game. That tooltip has
  no item link to give. Shipshape, Plunder and Storied do this, with a debug
  line that says what the tooltip held.
- What an addon adds to one of the game's tooltips (an item, a spell, a mob,
  a player, a node) comes under a blank line (`tip:AddLine(" ")`) and the
  addon's name in gold, as Tuppence's prices do. Both are added only when
  there is at least one line to put under them, and once per tooltip. The
  tooltips of an addon's own buttons and icons don't need it: their first
  line already says whose they are. Each addon's tests take the two lines
  off with `takeHeader`, which fails when they are missing.

### Classic Era behaviour we verified in game

- Buffs and HoTs cast by name (`/cast`) fail on low-level targets ("Target is
  too low level"). Cast from an action slot, the client picks the highest rank
  that can land. Downcast is built on this.
- A failed "too low level" cast still triggers the global cooldown, so a second
  `/cast` in the same macro can't be a fallback.
- A bare `/click Button` sends a key release. Secure action buttons ignore it
  unless `useOnKeyDown` is set to match `down` in a WrapScript pre-snippet.
- The restricted environment has no `UnitLevel` or `UnitIsUnit`, and macro
  conditionals have no level check.
- Emotes aim only at your current target. A name after the emote (`/cheer Bob`,
  or the target name given to `C_ChatInfo.PerformEmote`) is ignored: it gives
  a plain "You cheer." Addons can't change the target, so Huzzah sends a custom
  emote line naming the player instead.
- The jump key calls `JumpOrAscendStart` on press and `AscendStop` on release;
  `hooksecurefunc` on both is safe. A real hop is `IsFalling()` turning true
  just after a press.

## An addon's own notes

What concerns one addon only goes in that addon's own file,
`mods/classic/<Addon>/CLAUDE.md`, not here. It is read when work touches that
folder, and it stays out of the released zip because the `.toc` doesn't list
it.

- Pantry: its generated list of items for the macros, and the macros.
- Shipshape: its generated lists of trainer spells, of what talents
  change, and of how much buffs give.
- Tuppence: the auction house calls each game has, how it tells the Horde,
  Alliance and goblin houses apart, and what hasn't been seen in game.
- Gander: everything about its database. Read `mods/classic/Gander/CLAUDE.md`
  before touching Gander, GanderData, `mods/classic/tools/gander_*.py`,
  `mods/classic/data/gander_*.json`, `site/` or `worker/`. GanderData and
  `worker/` have a file that points there; `site/` has none, because
  everything in that folder is published.

## Releasing

1. Bump `## Version:` in the `.toc`.
2. Add `## <version> (<date>)` at the top of the addon's `CHANGELOG.md`. Write
   for players: what changed for them, in plain words, one bullet each.
3. Commit, push `main`, then push a tag `<Addon>/v<version>`.

The release workflow checks the tag against the `.toc` and changelog, runs that
addon's tests, builds the zip, uploads it to CurseForge, then makes the GitHub
release. Watch the run and report the CurseForge file id and release link.

If a GitHub release for the tag already exists, the workflow skips the upload:
that version was released by hand. For a first version uploaded by hand on
CurseForge, create the GitHub release with `gh release create` (pass the full
commit SHA to `--target`) instead of pushing the tag.

## Adding a new addon

1. Check the name is free on CurseForge: open
   `https://www.curseforge.com/wow/addons/<name>` as well as searching. The
   search leaves out unlisted projects, and one of those held "Windfall"
   (4 Dec 2026). A 404 there means free or still in review.
2. Add the addon folder, tests, `CHANGELOG.md`, and a 400x400 logo drawn by
   `mods/classic/tools/<addon>_logo.py` with the shared `badge.py` style.
3. Junction-link it into the game and have the player try it.
4. Write a CurseForge summary and description for the player to paste. The
   player creates the project, uploads 0.1.0 by hand, and sets the Issues
   tracker to External with
   `https://github.com/Zaphiruz/wow-addons/issues/new/choose`.
5. Put the project ID in the `.toc`: `## X-Curse-Project-ID: <id>`. An addon
   that works better with another one lists it with
   `## X-Curse-Optional: <slug>` (the last part of that project's CurseForge
   address), as Gander does for GanderData.
6. Add the addon's name to:
   - the Addon dropdown in `.github/ISSUE_TEMPLATE/bug.yml` and `feature.yml`
   - the `addons` list in `.github/workflows/issue-labels.yml`
   - a GitHub label of the same name (`gh label create <Addon>`)
   - the table in `README.md`

## Git

- Commit and push only when asked. Work happens on `main`.
- `main` moves by itself: a workflow merges Gander's data several times a
  day. Pull before working and again before pushing:
  `git -c credential.helper= -c "credential.helper=!gh auth git-credential" pull https://github.com/Zaphiruz/wow-addons.git main`
- The repository is public. The repo-local git email is the GitHub no-reply
  address on purpose; never commit with a personal email, and keep tokens and
  account names out of files. The CurseForge token lives only in the
  `CF_API_TOKEN` repository secret, which the player sets.

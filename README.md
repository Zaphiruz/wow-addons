# WoW addons

World of Warcraft addons, released to CurseForge from this repository.

| Addon | Game | What it does |
|---|---|---|
| [Bushel](mods/classic/Bushel) | Classic Era, Forever | Counts the herbs, ore and skins you gather by type, shown in tooltips |
| [Downcast](mods/classic/Downcast) | Classic Era | Lets macros cast the best rank of a buff or HoT that can land on a low-level player |
| [Gander](mods/classic/Gander) | Classic Era, Forever | Shows a mob's stats on its tooltip, remembers them in a bestiary for when the game hides them, and shares them with other players |
| [GanderData](mods/classic/GanderData) | Classic Era, Forever | The database Gander reads: what each mob casts and its stats, gathered by players. Optional |
| [Hattip](mods/classic/Hattip) | Classic Era, Forever | Says thanks for you, with an emote and an optional whisper, when someone buffs, resurrects or summons you or gives you something in a trade |
| [Hawker](mods/classic/Hawker) | Classic Era, Forever | Keeps a list of advert lines and says a random one with `/hawk` |
| [Hitched](mods/classic/Hitched) | Classic Era, Forever | Marry another player: propose on one knee, show "Married to ..." on tooltips, and divorce |
| [Hopscotch](mods/classic/Hopscotch) | Classic Era, Forever | Counts every hop off the ground, for each character and the whole account |
| [Huzzah](mods/classic/Huzzah) | Classic Era, Forever | Emotes and sends a message when your group, guild, a stranger nearby or you level up |
| [Pantry](mods/classic/Pantry) | Classic Era, Forever | Keeps you stocked: you list what you want in your bags and how many, it buys what is short when a merchant opens, fetches it from your bank, and tells you in town what is running low. Also keeps macros for your best food, water, potions, healthstone and bandage |
| [Plunder](mods/classic/Plunder) | Classic Era, Forever | Looting without the fuss: fast loot, clams and crates opened for you, your loot shown on screen, group rolls by your own rules, and a summary of each trade |
| [Shipshape](mods/classic/Shipshape) | Classic Era, Forever | A small window with a block for each person in your group: an icon for each buff they are missing, and for the oils, elixirs, potions, scrolls and food in your bags you haven't used; click an icon to cast or use it |
| [Storied](mods/classic/Storied) | Classic Era, Forever | Remembers your gear's history, who you grouped with and who helped you, and your level-ups and deaths |
| [Tuppence](mods/classic/Tuppence) | Classic Era, Forever | Scans the auction house and keeps the Horde, Alliance and goblin (shared) markets apart: three price lines on item tooltips, and a searchable window of every item with each house's price and the spread |

## Layout

```
mods/classic/<Addon>/      the addon itself, exactly as it goes in Interface/AddOns
mods/classic/tests/        mock-game tests, one folder per addon, plus tests for the tools
mods/classic/tools/        packaging, release and logo scripts
mods/classic/assets/       CurseForge logos
```

## Playing from this checkout

Link each addon folder into the game instead of copying it, so edits show up after `/reload`:

```powershell
New-Item -ItemType Junction -Path "<WoW>\_classic_era_\Interface\AddOns\Hawker" -Target "<repo>\mods\classic\Hawker"
```

Remove a link with `cmd /c rmdir <link>`. `Remove-Item` can delete the files it points to.

## Tests

```bash
pip install lupa
python mods/classic/tools/run_tests.py          # every addon plus the tools
python mods/classic/tools/run_tests.py Hawker   # one addon
```

The addon tests run the real Lua against a small fake of the WoW API. They run on every push to `main`.

## GanderData: Gander's database

GanderData is a separate, optional addon holding what each mob casts and the
stats players have seen. Gander reads it when it's installed. It is generated,
never edited by hand:

```
python mods/classic/tools/gander_import.py            # import, bump GanderData's version, delete the logs
python mods/classic/tools/gander_import.py --keep     # import, leave the log files alone
python mods/classic/tools/gander_import.py --dry-run  # only report
```

The importer reads two things from the game folders:

- **Combat logs.** Addons can't see which spell a mob casts on Forever, but the
  game's combat log file has it. Play with logging on (`/combatlog`, or Gander's
  "log combat" setting). It keeps one kind of fact: "this hostile mob used this
  spell".
- **Gander's saved database.** The stats you saw yourself. What Gander only
  heard from other players is left out.

No player or account name is written anywhere. Everything imported so far is in
`mods/classic/data/gander_data.json`; `mods/classic/GanderData/GanderData.lua`
is the same data for the game. When an import changes the data, GanderData gets
the next patch version and a changelog line, ready to release with its tag.

### Data from other players

Players can send what their Gander has learned with the "Send Gander data"
issue form. Gander makes the block to paste there: `/gander send` in game. The **Gander data** workflow checks each submission with
`mods/classic/tools/gander_submit.py` and sorts every fact in it:

- **It passes the checks** (a sane value, nothing in the database says
  otherwise): merged by the workflow, through a pull request it opens and
  merges itself.
- **A machine can't judge it** (a name the database doesn't have, or a value
  that differs from the database): it waits in `mods/classic/data/gander_held.json`
  and shows on one pull request, "Held Gander data". It goes in when a second
  sender reports the same thing, or when the repository owner approves that
  pull request. The owner can also comment `approve m3273 s5401`,
  `approve zones`, `approve words` or `drop ...` on it. Nobody else's approval
  or comment does anything, and what waits 90 days is forgotten.
- **Broken or impossible:** left out, and the sender is told.

A merge is not a release. The **GanderData release** workflow runs every four hours
and gives whatever was merged since the last release one new patch version. Nothing records who sent
what: a sender is only a scrambled marker, used to tell two senders apart.

A submission is one JSON block, shaped like one game's part of
`gander_data.json`:

```json
{"format": 1, "game": "forever", "locale": "enUS",
 "mobs": {"3238": {"name": "Stormhide",
                   "levels": {"22": {"at": 1795396923, "v": {"spd": 2, "ty": "Beast"}}},
                   "spells": {"5401": {"n": 4, "spawns": 2, "at": "2026-11-24", "build": "1.60.1"}},
                   "in": ["48"]}},
 "spells": {"5401": "Lizard Bolt"},
 "instances": {"48": {"minutes": 24.7, "name": "Blackfathom Deeps"}}}
```

`in` lists the dungeons (instance IDs) a combat log caught the mob casting in, and
`zones` (not shown) the open-world zones, by name: `"zones": ["The Barrens"]`. Both
are optional, and only the page and the importer write them: Gander's own sightings
carry the zone (`z`) instead. A zone name the database doesn't use yet waits like any
other new word.

### Combat logs from other players

What mobs cast is only in the combat log file, which an addon can't read. The
page in `site/` reads it instead, in the player's browser: they drop their
`Logs` folder on it, and it makes the same kind of block from what hostile mobs
cast and how long each dungeon took. The log never leaves their computer, and
no player's name is taken from it.

Casts are added up, so no part of a log may be counted twice.
`mods/classic/data/gander_logs.json` is the record of how many bytes of each
log the database has had, whoever sent it: the page and `gander_import.py`
both start a log where the record stops, and the intake refuses a block that
overlaps it. So dropping the whole folder again is always fine. A log is
known there by a scramble of its first line, which holds a time and the
game's version and nothing about the player.

- `site/gander-log.js` is the reader. It is `gander_import.py`'s log reader
  written again for the browser, and the tests in
  `mods/classic/tests/tools/test_gander_site.py` (they need Node.js) read the
  same logs with both and compare.
- The **Site** workflow publishes `site/` with GitHub Pages when it changes.
- The page is at https://zaphiruz.github.io/wow-addons/.
- `worker/` is a small Cloudflare Worker that files what the page sends as
  issues, so players don't need a GitHub account. It rebuilds each block from
  the fields the database has, so no free text reaches an issue, stamps it
  with a scrambled sender, and caps how much can be sent in a day.
  `worker/README.md` has the one-time setup.
- Until the Worker's address is in `site/config.js`, the page hands the player
  blocks to paste into the issue form instead. That way stays as the fallback.

## Tuppence: prices for other programs

Tuppence keeps only the latest price of each item. A program outside the game
that wants more (a history, a web page) can read an export:

```
python mods/classic/tools/tuppence_export.py                           # every saved file in the game folders, to mods/classic/dist/
python mods/classic/tools/tuppence_export.py Tuppence.lua -o out.json  # one saved file
python mods/classic/tools/tuppence_export.py --lists-only              # favourites, watch list, groups and saved filters, no prices
```

It reads the game's saved file (`WTF/Account/<account>/SavedVariables/Tuppence.lua`,
written at a `/reload` or a logout) and writes one JSON file per game, described by
[`mods/classic/data/tuppence_export.schema.json`](mods/classic/data/tuppence_export.schema.json):
every price with the time it was read, each item's category, the
player's favourites, watch list, groups and saved filters, and the
player's own auctions sold, won, run out and cancelled, as Tuppence read
them from the auction house's letters. How the filters
pick items is in [`tuppence_filters.md`](mods/classic/data/tuppence_filters.md),
so another program can give the same rows as the addon, and
`tuppence_filter_cases.json` beside it holds cases to test that against
(`python mods/classic/tools/tuppence_filter_cases.py` remakes it from the addon's code). No account or
character name goes into it.

## Releasing

1. Bump `## Version:` in the addon's `.toc`.
2. Add a `## <version> (<date>)` section at the top of its `CHANGELOG.md`.
3. Commit, then tag and push:

   ```bash
   git tag Hawker/v0.2.0
   git push origin main Hawker/v0.2.0
   ```

The release workflow checks the tag matches the `.toc`, runs the tests, builds the zip, uploads it to CurseForge with that version's changelog, and attaches it to a GitHub release. A version containing `beta` or `alpha` is uploaded as that release type.

To see what would be sent without uploading:

```bash
python mods/classic/tools/package.py Hawker
python mods/classic/tools/release.py upload Hawker --dry-run
```

### One-time setup per addon

1. Create the project on CurseForge and upload the first file by hand.
2. Copy the project ID from the project page into the `.toc`: `## X-Curse-Project-ID: 123456`.
3. Optionally make a GitHub release for that first version, so it doesn't upload again:

   ```bash
   python mods/classic/tools/release.py notes Hopscotch > notes.md
   gh release create Hopscotch/v0.1.0 mods/classic/dist/Hopscotch-0.1.0.zip --target main --title "Hopscotch 0.1.0" --notes-file notes.md
   ```

   The release workflow still runs the checks and tests for that tag, but skips the upload because the GitHub release already exists.

### One-time setup for the repository

Create a CurseForge API token at https://authors.curseforge.com/#/settings/api-tokens and save it as a repository secret named `CF_API_TOKEN` (Settings, Secrets and variables, Actions).

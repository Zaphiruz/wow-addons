# Gander

What is particular to Gander and its database, on top of the `CLAUDE.md` at
the top of the repository. It covers the Gander and GanderData addons, the
importer and intake scripts (`mods/classic/tools/gander_*.py`), their data
(`mods/classic/data/gander_*.json`), the page players send from (`site/`) and
the Worker it sends to (`worker/`). Paths below start at the top of the
repository, and `tools/` and `data/` mean the ones under `mods/classic`. This
file is not in the `.toc`, so it isn't in the released zip.

## GanderData, Gander's database

- GanderData is its own addon: what each mob casts, and stats players have
  seen, per game (`forever`, `classic`). Gander lists it as an optional
  dependency and treats it as a third source after "seen" and "heard": the
  most recent sighting wins, and a live reading beats everything. Without it
  Gander works alone, and has no Casts line on Forever.
- `mods/classic/GanderData/GanderData.lua` is generated: never edit it by hand.
  Run `python mods/classic/tools/gander_import.py`. It reads new combat logs
  from both games' `Logs` folders and the saved Gander database under `WTF`
  (own sightings only, never what was heard or from whom) into
  `mods/classic/data/gander_data.json`, then rewrites the Lua file.
- Every data change is a patch version: when an import changes the data, the
  importer bumps GanderData's `.toc` and adds the changelog line itself. Commit
  that and push the `GanderData/v<version>` tag as for any release. `--no-bump`
  skips it.
- The importer deletes each log it has finished unless `--keep` is given; ask
  before running it without `--keep`.
- The game keeps its current log file open until the client exits, even after
  logging is switched off, so that file can't be deleted while the game runs.
  The importer remembers how far it read and deletes it on a later run.
- Casts are added up, so no part of a combat log may be counted twice.
  `data/gander_logs.json` is the record of how many bytes of each log the
  database has had. A log is known by `log_id`: a scramble of its first line
  (a time and the game's version, nothing about the player). The importer
  starts each log where the record stops and moves the record on; the page
  fetches the record, does the same, and puts `logs` (log id to first and
  last byte) in each block; `gander_submit.py` refuses a block that overlaps
  the record. Never edit that file by hand, and commit it with every import.
- A send split into several blocks numbers them (`part` of `parts`): together
  they are one read of their logs, and each is taken once.
- A block with casts and no `logs` is still taken, for older copies of the
  page. The page only trusts the record over its own `localStorage` when the
  Worker says it passes `logs` on (`"logs": true` on a GET).
- Data only ever grows: a later import adds spells, counts and newer
  sightings, it never removes a mob or a spell.
- A mob's `in` is the dungeons (instance IDs, never names) a combat log
  caught it casting in. The importer and the page write it; the generated Lua
  gives it to Gander as `inside`, with the dungeons' names in `dungeons`, and
  only for instances the database has a name for. Logs read before
  GanderData 1.0.7 didn't keep it, so those mobs have no dungeon until the
  dungeon is logged again. Gander's own sightings carry the zone (`z`), which
  is the dungeon's name when the mob was seen inside one.
- A mob's `zones` is the open-world zones a combat log caught it casting in,
  by name: the name on the log's last `ZONE_CHANGE` line with difficulty 0.
  From a submission a zone is a word like any other: it goes in when the
  database already uses the name, and waits as `t:z:<name>` otherwise
  (`approve zones`). The generated Lua gives Gander the list as `zones`; a
  GanderData.lua made before that has no such table, which Gander reads as
  empty.
- What `ZONE_CHANGE` lines look like in real Forever logs (27 Nov 2026): one
  at every zone border, so also every few seconds on a flight path. A log
  starts with the placeholder zone "UNKNOWN AREA" and the real one a second
  later. Leaving a dungeon once gave `ZONE_CHANGE,0,"Stranglethorn Vale",1`,
  a continent with a dungeon's difficulty, so instance IDs 0 and 1 are never
  instances. A dungeon's map also came with difficulty 0
  (`2970,"The Drowned City",0`): its mobs are then filed under a zone of the
  dungeon's name, which Gander lists as the dungeon all the same.
- When the record says part of a log on disk is already in the database, the
  importer still reads that part for where its mobs were (`take_places`):
  it adds dungeons and zones to mobs the database has, and counts nothing.
- The bestiary files a place under Dungeons when its name is one of
  GanderData's `dungeons`, or when the player met a mob there while
  `IsInInstance()` said `party` or `raid` (`GanderDB.dungeons`). `/gander
  debug` prints the zone and instance kind the game reports.
- Account folder names are private: the importer finds the saved database by
  pattern and never writes its path anywhere.
- Other players send data as issues (label `gander-data`). The "Gander data"
  workflow runs `tools/gander_submit.py`: facts that pass the checks are
  merged by a pull request the workflow opens and merges itself; new names
  and values that disagree with the database wait in
  `data/gander_held.json` until a second sender agrees or the owner approves
  the "Held Gander data" pull request (or comments `approve ...` / `drop ...`
  on it). Never edit `gander_held.json` by hand.
- A mob can be listed without a name: Gander's own sightings from before it
  kept names have none. What a submission sends for such a mob goes in
  (stats, casts, dungeons, zones) while the name it offers waits, so
  GanderData.lua can hold casts for a mob that isn't in `names`, and Gander
  shows it as "Mob #<id>". The checks on the file count a mob as listed by
  its casts or stats, never by its name: a check that wanted a name failed
  the intake run for issue 83.
- Those merges don't bump the version. The "GanderData release" workflow does
  that every four hours when there is new data and releases it, so don't push a `GanderData/v...` tag for
  data: run that workflow by hand if a release can't wait.
- GitHub starts scheduled runs hours late or not at all (a 09:17 UTC run came
  at 19:07). A late release is GitHub's clock, not a broken workflow:
  `gh run list --workflow gander-release.yml` shows when the runs came.
- `main` now moves by itself. Pull before working on GanderData or running
  the importer:
  `git -c credential.helper= -c "credential.helper=!gh auth git-credential" pull https://github.com/Zaphiruz/wow-addons.git main`
- Gander's `/gander send` window makes the submission block in Lua
  (`buildBlock`). Its format and `gander_submit.py`'s checks must change
  together: Gander's tests run each block through `gander_submit.validate`.
- `site/` is the page players send combat log data from, published by the
  "Site" workflow with GitHub Pages. `site/gander-log.js` reads a log exactly
  as `gander_import.py`'s `Reader` does and makes submission blocks from it:
  change the two readers together. `test_gander_site.py` reads the same logs
  with both and runs every block through `gander_submit.validate`. It needs
  Node.js (`node`), and is skipped without it.
- `worker/gander-worker.mjs` is the Cloudflare Worker the page sends to. It
  files each block as a `gander-data` issue with the owner's token, which is
  why `sender_of` believes a `sender` stamp only on the owner's own issues.
  Its `tidy()` must keep every field `gander_submit.validate` accepts and
  nothing with free text: `test_gander_worker.py` sends sample blocks through
  both and compares. A new field in the format goes in all three places
  (Gander's `buildBlock` or the page, `tidy()`, `validate`).
- The Worker's token and salt are Cloudflare secrets the owner sets with
  `npx wrangler secret put`. Never ask for them, read them or write them
  anywhere, and never run `wrangler secret` yourself. Its address goes in
  `site/config.js`.
- Deploying the Worker is part of releasing a change to it, like pushing a
  tag: don't leave it for the owner. Run its tests, then from the repository's
  top folder `npx wrangler deploy --config worker/wrangler.toml` (without
  `--config` wrangler publishes `site/` as a different Worker). A redeploy
  keeps the secrets. Wrangler is signed in on the owner's machine; if
  `npx wrangler whoami` says it isn't, say so and leave the login to the
  owner. The first setup is still the owner's (`worker/README.md`).
- Check the live Worker with a GET only (it answers with its state, and
  `"logs": true` once it passes the record of logs on). A POST that gets
  through files a real issue under the owner's name, and the intake merges it
  within a minute: a probe meant to be refused once went in as data, because
  the new version wasn't live at every location yet. Try refusals against the
  Worker's tests or a local stand-in, never the live address.
- Try the page with the `gander-site` preview (`python -m http.server` on
  `site/`). Text from a log goes on the page with `textContent`, never as HTML.
- Chrome and Edge won't let a page keep a folder under `Program Files`
  (`showDirectoryPicker` and stored handles are blocked there), which is where
  the game installs by default. So the page takes dropped or chosen files and
  remembers what it sent in `localStorage` instead.
- Issue text is untrusted. The workflow never puts it in a command, and the
  only free text taken from a submission is a name that passes
  `good_name` and is then held. Keep it that way when changing either.

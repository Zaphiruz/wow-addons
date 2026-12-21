# Shipshape

What is particular to Shipshape, on top of the `CLAUDE.md` at the top of the
repository. This file is not in the `.toc`, so it isn't in the released zip.

## The list of trainer spells

- `ShipshapeSpells.lua` is generated: never edit it by hand.
  `python mods/classic/tools/shipshape_spells.py` makes it from
  `mods/classic/data/shipshape_spells.json`, and Shipshape's tests fail when
  the two disagree.
- The data is Wowhead's class spell lists (abilities and talents) for each
  game. To gather it again, paste `mods/classic/tools/shipshape_spells.js`
  into the browser console on a Wowhead page and give the text to
  `shipshape_spells.py take <game> <file>`. The tool's first lines say what
  becomes a step of a spell's ladder.
- Wowhead's "classic" lists also hold Season of Discovery copies of spells
  (numbers from 400000) with the same name and rank, which is why a rank's
  unsold copies are dropped.
- A Wowhead page can't send to `localhost`: its pages upgrade every request
  to https. Moving the page to a `http://127.0.0.1` address with the text in
  it does work.
- Both games fill tooltips through `TooltipDataProcessor`
  (`Blizzard_SharedXMLGame/Tooltip/TooltipDataHandler.lua` is the same file on
  both branches). Shipshape adds to a spell's tooltip with
  `TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Spell, fn)`;
  `fn` gets the tooltip and its data, and `data.id` is the spell. From the
  source, not yet seen in game.
- The list of ranks in a spell's tooltip (0.10.0) is one `AddDoubleLine` for
  each rank: the rank and its level at the left, what it is to you at the
  right. How that looks under the game's own lines, and whether a talent's
  tooltip in the talent window gets the list too, is not yet seen in game.
  What the list says came from the other addon's public notes ("lists that
  spell's ranks in the tooltip"), not its code.
- A macro on a bar has a tooltip of its own kind, `Enum.TooltipDataType.Macro`
  (25, in both games' documentation), so the call for spells doesn't run for
  it: a player's friend saw no ranks on a "#showtooltip Wrath" macro
  (0.10.0, 12 Dec 2026). What the macro shows is in the data's first line:
  `data.lines[1].tooltipType` (0 an item, 1 a spell) and `tooltipID`. Those
  two names are not in Blizzard's documentation; they are how other public
  addons read it (ElvUI, NDui, ShestakUI and its Classic version). 0.10.1
  reads them that way, not yet seen in game. `/shipshape debug` says "spell
  N in a macro" or "a macro's tooltip shows no spell (kind, number)".

## The list of how much buffs give

- `ShipshapeBuffs.lua` is generated: never edit it by hand.
  `python mods/classic/tools/shipshape_buffs.py` makes it from
  `mods/classic/data/shipshape_buffs.json`; the tool tests fail when the two
  disagree. Its data is the same game tables as the talents', from
  wago.tools (`fetch`, then `take <game> <folder>`, with `python -I`). The
  tool's first lines say what it keeps.
- An item isn't asked for while one buff on you gives at least as much of
  each thing the item's buff would (0.13.0). The player asked for this for
  every consumable, scrolls too (21 Dec 2026), and chose it over "only when
  they don't stack": an elixir that would add on top of a class buff is
  left out too.
- Classic Era keeps an amount as `EffectBasePoints + EffectDieSides`;
  Forever as `EffectBasePointsF`, with armor as aura 674. Food gives its buff
  through another spell; Forever's food passes its amount to one Well Fed
  spell for every level (aura 227), so that Well Fed's amount is read in game
  from the aura's `points`. That `points` holds it is from the modern
  `AuraData`, not yet seen in game; without it nothing is matched by that
  buff.
- Not compared: a buff given as a share (Blessing of Kings), and an effect
  of an item the tool has no word for (marked "x", so the item still shows).

## The list of what talents change

- `ShipshapeTalents.lua` is generated: never edit it by hand.
  `python mods/classic/tools/shipshape_talents.py` makes it from
  `mods/classic/data/shipshape_talents.json`, and Shipshape's tests fail when
  the two disagree. The tool's first lines say how the file is packed.
- The data is the game's own tables, which wago.tools publishes as CSV for
  each build (`https://wago.tools/db2/<Table>/csv?build=<build>`, builds at
  `https://wago.tools/api/builds`: `wow_classic_era` and `wowf`). To gather
  it again: `shipshape_talents.py fetch <game> <build> <folder>` downloads
  the tables into a folder outside the repository, and
  `shipshape_talents.py take <game> <folder>` reads them into the JSON and
  prints a note for everything it left out. The downloads are untrusted
  data: run the tool with `python -I`.
- How a talent changes a spell, in those tables: the talent's spell has an
  effect with aura 107 (add an amount) or 108 (add a percentage), the
  effect's `EffectMiscValue_0` says which number of the spell (0 damage or
  healing, 1 duration, 5 range, 7 crit, 10 cast time, 11 cooldown, 14 cost
  and so on: `OPS` in the tool), and its `EffectSpellClassMask` picks the
  spells: every spell of the same family (`SpellClassOptions`) that shares a
  bit with it.
- Classic Era keeps a rank of a talent as a spell of its own (`Talent`,
  `SpellRank_0..8`). Forever's talents are traits: the class's tree
  (`SkillLineXTraitTree`) has nodes, a node entries, an entry a definition
  with the talent's spell, and the amount at each rank is a curve
  (`TraitDefinitionEffectPoints` to `CurvePoint`). Forever's talents are not
  Classic Era's: many are reworked or new.
- A talent's key in the file is what the game calls it by: `Talent.ID` on
  Classic Era (taken to be `talentInfo.talentID`, not yet seen in game) and
  the talent's spell on Forever. One the game numbers differently is found
  by its name, and `/shipshape debug` counts those ("found by name, not by
  number").
- Left out, on purpose: talents that change no number of a spell (they do
  something when a thing happens: about 48 on Classic Era, 85 on Forever),
  talents you cast (Inner Focus, Presence of Mind, Shadowform and the like),
  passive spells and Season of Discovery spells (numbers from 300000) as
  things a talent changes, and kinds of change the tool has no word for
  (the `take` notes list them).
- A spell's work is often done by a hidden spell of the same name, and the
  talent's mask has the hidden one: Forever's Prayer of Mending is cast as
  401859 and heals as 401863, Penance is cast as 402174 and hits as 402284,
  Classic Era's Lightning Shield is cast as 324 and strikes as 26364. A
  priest saw no Twin Disciplines on Prayer of Mending (0.12.0, 13 Dec 2026).
  So a change to a hidden spell is given to every spell of the class with
  its name. Hidden means it costs nothing (under one whole point: the hidden
  half of Execute "costs" a tenth of a point of rage). Two spells of one
  name that each have a cost stay apart: Forever's bear and cat both have a
  Swipe. One side effect that nobody sees: the warlock's several hidden
  "Invocation" spells on Forever share each other's talents.
- Wowhead's page for a talent's spell has a "Modifies" tab (the `modifies`
  list in the page) with every spell the masks match, and the casting spell
  of a hidden one as well. 27 Forever talents (warrior and mage) were held
  against it on 13 Dec 2026 and agreed, but for two the tool leaves out on
  purpose. Wowhead refuses pages read one after another from a script: it
  answered 405 after about 30. Read a few by hand; don't loop over them.
- Known gaps in what the tables give:
  - Classic Era's Improved Arcane Missiles matches no spell: its mask shares
    no bit with Arcane Missiles in the 1.15.9 tables. Not explained.
  - A talent whose work is done through a hidden spell gives nothing or
    only part: most totem and weapon-imbue talents, Feral Instinct, and
    Improved Seal of Righteousness (lists Judgement of Righteousness only).
  - Some flat amounts are only "+N effect" (Improved Vampiric Embrace,
    Permafrost).
  - A few hidden spells that aren't passive are listed (the mage's
    "Chilled").
- In the game, from Blizzard's source and documentation, none of it seen in
  game yet:
  - Classic Era: your points come from
    `C_SpecializationInfo.GetTalentInfo({ specializationIndex, talentIndex, groupIndex, isInspect, isPet })`
    for each tab (`GetNumTalentTabs`, `GetNumTalents`); its result has
    `talentID`, `name`, `rank`, `maxRank`. The talent window fills its
    tooltip with `GameTooltip:SetTalent(talentID, inspect, pet, group)`
    (`Blizzard_TalentUI/TalentUI.lua`), which Shipshape hooks with
    `hooksecurefunc`. Whether the call for spells also runs for that tooltip
    isn't known; Shipshape's heading is added once either way.
  - Forever: `C_SpecializationInfo.GetCombatConfigIDForSpecGroup` (or
    `C_ClassTalents.GetActiveConfigID`), then `C_Traits.GetConfigInfo`,
    `GetTreeNodes`, `GetNodeInfo` (`activeRank`), `GetEntryInfo`
    (`definitionID`) and `GetDefinitionInfo` (`spellID`). The talent window
    tells `EventRegistry` "TalentDisplay.TooltipCreated" with the button and
    the tooltip after it has drawn it (`TalentDisplay.lua`); the button has
    `GetSpellID` and `GetNodeInfo` (`currentRank` counts a rank picked and
    not yet learned). `RegisterCallback` needs an owner that is a table.
  - What the game said of your talents is kept until
    `CHARACTER_POINTS_CHANGED`, `PLAYER_TALENT_UPDATE`,
    `ACTIVE_TALENT_GROUP_CHANGED` or `TRAIT_CONFIG_UPDATED`, and for 30
    seconds at most. An answer with no talents in it isn't kept.
- The heading ("Shipshape" under a blank line) is put on a tooltip once for
  each time it is filled: `W.heading` remembers the tooltip until its
  `OnTooltipCleared`.

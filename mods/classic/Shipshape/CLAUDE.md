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

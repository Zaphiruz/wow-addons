# Pantry

What is particular to Pantry, on top of the `CLAUDE.md` at the top of the
repository. This file is not in the `.toc`, so it isn't in the released zip.

## The list of items for the macros

- `PantryItems.lua` is generated: never edit it by hand.
  `python mods/classic/tools/pantry_items.py` makes it from
  `mods/classic/data/pantry_items.json`, and Pantry's tests fail when the two
  disagree.
- The data is Wowhead's tooltips for food and drinks, potions, bandages and
  healthstones, for each game. To gather it again, paste
  `mods/classic/tools/pantry_items.js` into the browser console on a Wowhead
  page and give the text to `pantry_items.py take <game> <file>`. The tool's
  first lines say what it keeps and what it leaves out on purpose (food that
  restores a share of your health, potions that restore both,
  battleground-only items).
- Food and drink with a buff are on it since 0.8.0, marked `:b`, or `:f` when
  the buff only raises Fishing or Herbalism.
- An item's level is the tooltip's "Requires Level", not the list page's
  `reqlevel`, which is wrong for some (Tough Jerky: 6).
- The same item restores different amounts in the two games (Tough Jerky: 61
  in Classic Era, 73 on Forever), so each game has its own list.
- Wowhead's page can't `fetch` a `127.0.0.1` address and `window.open` there
  moves the tab itself. To get a long text out of the page without pasting:
  keep it in `localStorage`, and move the tab to the local address once for
  each piece of about 14,000 characters, going back to a Wowhead page in
  between. Many page loads in a row get a 403 for a while.

## Moving up with your level

- With Move up ticked, the version for your level is the only one bought.
  Until 0.7.1 a merchant without it sold you the next best; a player at 45
  got Moonberry Juice on top of their Morning Glory Dew and said it
  shouldn't have bought anything (Forever, 13 Dec 2026). Don't bring the
  next best back without asking.

## The notice in town

- "In town" is `IsResting()`: a whole city, and only the inside of an inn.
  The game has no flag for a town's streets; the subzone's name is all there
  is, and nothing marks a name as a town. Learning towns from where a
  merchant was opened was offered to the player and not asked for.
- That the notice stays up and follows the bags (0.6.0) is not yet seen in
  game. For a moment after logging in the bags aren't believed
  (`LOGIN_WAIT`), so the notice can't come up with wrong numbers.
- The bank's count on the notice (0.7.0) is `C_Item.GetItemCount(id, true)`
  less what the bags hold (the same arguments in both games'
  documentation). That it answers with the bank closed and away from a
  banker is from other addons' practice, not yet seen in game here.

## The macros

- A macro is made only when its box is ticked. While the game is loading the
  macros `GetNumMacros` says none (a guess from how other addons behave, not
  seen), and a macro made then would be there twice.
- The macro text is `#showtooltip` and `/use item:<number>`. That the button
  then shows the item's picture and count is from other addons' practice,
  not yet seen in game here.
- Food: one with a buff while you aren't Well Fed, ordinary food once you
  are. Conjured food and water go before bought ones even when weaker. The
  player agreed to both (13 Dec 2026). A drink with a buff is used only when
  it is the only drink: its buff is called Well Fed too, so it is expected to
  put out the food's (a guess, not seen in game).
- Every food and drink buff on Forever is called "Well Fed" (from its spell
  tables), and so are most on Classic Era. The others there have names that
  potions and scrolls share ("Increased Stamina"), so they are told by spell
  number (`FOOD_BUFFS`).
- That Pantry can read your own buffs on Forever outside a fight, and that
  the button changes when Well Fed comes and goes, is not yet seen in game.
  While the game hides them the last answer counts, and ordinary food is used
  before there was one. `/pantry debug` says what it sees.
- A bandage needs First Aid, which the list doesn't have. Pantry asks
  `C_Item.IsUsableItem` (in both games' documentation); that it answers
  false for a bandage above your skill is a guess. `/pantry debug` names the
  bandages it passed over.
- `CreateMacro`, `EditMacro`, `DeleteMacro` and `PickupMacro` are what
  Blizzard's macro window calls in both games. The most general macros is
  the global `MAX_ACCOUNT_MACROS` on Classic Era and
  `Constants.MacroConsts.MAX_ACCOUNT_MACROS` on Forever (120 in both).

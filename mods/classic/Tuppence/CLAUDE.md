# Tuppence

The auction house scanner. Three markets are kept apart: `H` (Horde house),
`A` (Alliance house) and `S` (the goblin houses, which share one market).
Agreed with the player on 7 Dec 2026: both games, lowest buyout for one,
only the latest scan of each market, a line per market on item tooltips
(grey after 3 days, changeable), and a window with one Spread column
(dearest minus cheapest).

## What each game gives

- Classic Era has the old calls: `QueryAuctionItems(text, minLevel, maxLevel,
  page, usable, rarity, getAll, exactMatch, filterData)` (Blizzard passes
  `false` and `-1` for usable and rarity when nothing is filtered),
  `CanSendAuctionQuery()` (can search, can search the whole house),
  `GetNumAuctionItems("list")`, `GetAuctionItemInfo("list", i)` (the 10th
  value is the buyout, the 17th the item's number),
  `GetAuctionItemLink("list", i)` and the `AUCTION_ITEM_LIST_UPDATE` event.
  Its window is `AuctionFrame` (Blizzard_AuctionUI, loaded when an auctioneer
  is first spoken to).
- Forever has `C_AuctionHouse` only: `SendBrowseQuery` with an empty search
  gives one `BrowseResultInfo` per item (`itemKey`, `minPrice`,
  `totalQuantity`), in batches fetched with `RequestMoreBrowseResults` until
  `HasFullBrowseResults()`. Every message waits for
  `IsThrottledMessageSystemReady()`. Its window is `AuctionHouseFrame`. The
  documentation flags no auction result as secret. `ReplicateItems` (the
  whole house, auction by auction) exists too and isn't used.
- Neither game has a call that says which auction house is open. That is
  worked out in `marketHere`: what the player said for the place
  (`/tuppence market`), the auctioneer's faction (`UnitFactionGroup("npc")`),
  Classic Era's map numbers, the place's English name, and "no faction
  means goblin" only once a faction has been seen from an auctioneer.

## Lists and filters (0.2.0)

Agreed with the player on 10 Dec 2026: the game's categories at least, the
player's own groups, favourites, a watch list that reports after a scan,
filters on quality, price, spread, quantity and category, any of them
turned round ("not"), by buttons and by typing, and saved sets of filters.

- A filter is a small record in `TuppenceDB.window.filters`:
  `{k="cat",class,sub}`, `{k="list",list="fav"|"watch"|"g:<group>"}`,
  `{k="house",m}`, `{k="name",text}`, or
  `{k="num",f="qty|price|spread|pct|houses|quality",op,v,v2,at}` where `op`
  is `<`, `<=`, `>`, `>=`, `=` or `range` and `at` is `any`, `H`, `A`, `S`
  or `sum` (quantity only). `no = true` turns any of them round.
  `Filters.clean` drops whatever isn't one of these, so a saved filter a
  later version doesn't know is lost quietly, not an error.
- Filters of different kinds must all hold. Two categories, two lists or two
  qualities mean either. A "not" always holds on its own.
- Typed words go through `Filters.apply`, which returns the words that
  weren't filters (they stay in the search box as a name search) and a line
  for each word it couldn't read. A category or group is matched by its
  name in lower case, letters and digits only, with a final "s" dropped, so
  "herbs", "Herb" and "trade goods" all work.
- "spread>.25" and "spread>25%" are the same: a spread of 1 or less with no
  coin letters is taken as a share. "spread>5s" is in coin.
- Categories come from `GetItemInfoInstant` (class and sub-class numbers,
  asked once per item number) and their names from `GetItemClassInfo` and
  `GetItemSubClassInfo`. Classic Era's Trade Goods have no sub-categories
  (Blizzard's auction code says they came with TBC), so "herb" is not a
  category there; Forever has them. The left list shows only categories
  that scanned items are in.
- Quantity: a scan saves `q` beside `p`. On Classic Era every lot of an item
  counts, with or without a buyout, but only items that have a price are
  kept. On Forever it is the browse result's `totalQuantity`, added up over
  the lines of one item. Since 0.3.2 the tooltip doesn't show it.
- The watch report compares the market's prices before and after the scan,
  so a house's first scan reports nothing. It stops at 10 lines.
- The menu (`TuppenceMenu`), the number form (`TuppenceEditor`) and the name
  form (`TuppencePrompt`) are Tuppence's own frames, made the first time
  they are wanted. Escape shuts each, and so does hiding the window.
- An error while a scan finishes (after its prices are saved) used to pass
  without a word, because the step runs under `pcall`. It now says
  "something went wrong as the scan finished".

## The minimap button (0.3.0)

The same button as Pantry's and Shipshape's: `TuppenceMinimapButton` on the
minimap's edge at `TuppenceDB.minimap.angle`, hidden by
`TuppenceDB.minimap.hide`. It shows to start with, as theirs do (the
player asked for "an option for a minimap icon in the settings"; showing
by default was my call). It starts at 150 degrees, the upper left, because
Shipshape starts at 170, Pantry and Plunder at 200 and Gander at 225.
Building it runs under `pcall`, like the settings page.

## Coins and the tooltip heading (0.3.1)

The player asked for "the coin symbols like the AH does" and "a mod header
so i understand the tooltip" (11 Dec 2026, with a screenshot of a tooltip
full of other addons' lines, where Tuppence's one line sat straight under
another addon's).

- `coins()` calls the game's `GetMoneyString(copper, true)` under `pcall`.
  It is the same function in both games (Blizzard_SharedXML's
  FormattingUtil.lua): a number and the coin's picture for each of gold,
  silver and copper that isn't zero, and letters instead when the player
  has the colourblind setting on. If it fails, the old coloured letters.
- Every price shown uses it: tooltips, the window, a filter's chip and the
  watch report. Typed filters still take letters (`price<5s`).
- The tooltip lines start with a blank line, then "Tuppence" on the left
  and "lowest buyout each" in grey on the right. The right-hand words were
  my call, not asked for.
- The window's four price columns went from 84 to 104 wide for the coin
  pictures. That 104 is enough for a price in the thousands of gold is a
  guess: the mock can't measure text.

## The window keeps its list (0.3.3)

The player asked why the window made the game lag (12 Dec 2026). Their
Forever data held 42,005 items (two houses), 1,478 of them without a saved
name. Only 16 rows are ever drawn; the cost was that every click filtered
and sorted the whole list again, and each batch of late names made the
whole list again twice a second.

- `Data.base()` is kept until the prices change. Whoever changes them calls
  `Data.changed()` (a finished scan, `/tuppence forget`). `refreshWindow()`
  no longer does, and takes no argument.
- A late name goes onto its item in place (`Data.named`) and shows on its
  row half a second later. The order by name and a search are put right
  once no name has come for two seconds (`settle`), so a stream of names
  costs one sort.
- Each order asked for is made once (`orders["H+"]`, `"name-"`...) and
  kept until the prices change. A filter or a search is one pass over the
  order in use, with no sort. With no filter and no search the list is the
  order itself.
- An item with no value for the column comes last, and items of equal
  value go by item number then suffix (`tie` is a number; it used to be
  the key as text, so "13478" came before "2589").
- A row's coins are made into text the first time it is drawn after the
  window is opened (`rec.text`); opening makes them again because the
  colourblind setting changes them.
- The categories' names and order are made once for a list of items
  (`side.cats`).
- The kept list is large: about 55 MB for 42,000 items in the mock (a
  record is a table of some 14 named fields plus two small ones). It is
  let go once the window has been shut for a minute (`KEEP`). Records as
  plain arrays would roughly halve that; not done.
- Timed in the mock with 42,000 items (not in game), before and after:
  a filter 28 to 106 ms, now 17; a star 155 ms, now 1; a heading 178 ms,
  now about 50 the first time and nothing after; names loading 6 s of
  work in 10, now none; scrolling 0.1 ms both. Opening is still 150 to
  200 ms when the list has to be made.

## The quick scan (0.4.0)

The player asked what would make a scan faster (11 Dec 2026), was given
three ways, and said "now build the quick scan" (12 Dec 2026): reading
only the watch list, the favourites, a group or a category. Where it is
started from, the wording and what happens to an item that isn't found
were my calls.

- A scan is a list of searches (`scan.searches`). The whole house is one
  search for everything. Each search collects into `scan.part`, which is
  put into the scan's own tables when the search is done (`nextSearch`).
  An item that a later search finds again takes the later numbers.
- A category is one search with the game's category filter, the same
  shape in both games: `{ { classID =, subClassID = } }`, the 9th argument
  of `QueryAuctionItems` on Classic Era and `itemClassFilters` of the
  browse query on Forever. A whole category leaves `subClassID` out.
  Blizzard's own windows build theirs with `AuctionCategoryMixin:AddFilter`
  (Blizzard_AuctionData.lua in both branches).
- A list is one search for each name. On Classic Era it is the exact name
  (the 8th argument, which Blizzard's window sets for text typed in
  quotes) and every page of it. Forever's browse query has no such flag,
  so the name is searched as part of a name. An item with a suffix is
  searched by the item's own name ("Bandit Buckler"), not exact, in both
  games: whether a house can be searched for "of the Bear" isn't known.
- The name comes from the saved names, or from `GetItemInfo`. With no
  name, or one longer than the 63 letters a search takes, the item is
  skipped and keeps its price.
- At the end (`finishQuick`) every item the scan looked for or found is
  changed, and nothing else: a found item gets its price, its quantity
  and its own time in `t`; one looked for and not found loses all three.
  What a search turns up beside what was asked ("Bolt of Linen Cloth"
  under "Linen Cloth") is kept too: the house gave all of it.
- A house whose first scan is a quick one gets `at = 0`, which reads as
  "in part". A whole scan replaces the entry, so `t` and `qat` go.
- `Lists.report` takes the items read as a fourth argument, says nothing
  of the other watched items, and nothing at all when none was read.
- `Data.cats()` gives the categories without making the window's list
  (the list is some 55 MB for the player's house), and typed category
  words use it. `Filters.picks` turns "watch", a group's name or a
  category word into what to scan.
- Forever's `C_AuctionHouse.SearchForItemKeys(itemKeys, sorts)` would ask
  for a whole list in one message. It isn't used: an item key holds an
  item level, which Tuppence doesn't save, and whether a key with level 0
  matches isn't known. It is the thing to try if lists are slow there.

## The export for other programs

The player wants a web viewer with prices over time, built somewhere else
("lets make a schema of exported data and ill make a different app
elseware to use it", then "also allow for exporting of favorites,
watchlists, custom queries, and custom item categories", 12 Dec 2026). A
script reads the game's saved file. The app is being built by another
session in `D:\code\tuppence`; the player said "Yes, add categories" and
then "support the app session as much as needed" (12 Dec 2026), which is
why 0.4.1 saves what the export was missing.

- **The website has its own copy of the script's rules**, in
  `apps/frontend/src/lib/savedFile.ts` of the Zaphiruz/tuppence
  repository, because it reads `Tuppence.lua` itself. A change to the
  shape of the saved data (`p`, `q`, `t`, `w`, `wq`, `g`, `kinds`,
  `ledger`, the lists, the filters) or to `tuppence_export.py` needs the
  same change there: tell the app session, or the player, when it is
  made. The player agreed to this rule on 12 Dec 2026. One difference is
  meant: the site's `exportedAt` is the file's last-changed time, the
  script's is when it ran.
- `mods/classic/tools/tuppence_export.py` writes JSON described by
  `mods/classic/data/tuppence_export.schema.json` (format `tuppence-export`,
  version 1). With no arguments it reads every account's `Tuppence.lua`
  under the two game folders and writes
  `mods/classic/dist/tuppence-export-<era|forever>.json` (`dist/` isn't in
  git). A second account of one game is `-2`: the account's name is never
  written or printed.
- "Custom queries" are the saved sets of filters (`sets`), exported as
  `queries`, with the filters in use as `filtersInUse`. "Custom item
  categories" are the groups. A filter is written in full words
  (`category`, `number`, `spreadPercent`...), not the addon's short ones,
  and the schema says how a set of filters picks items so another program
  can apply them. `filter_of` follows the addon's `clean`: change one,
  change the other.
- Since 0.4.1 the addon saves three things only the export reads:
  `TuppenceDB.addon` (its version, from `C_AddOns.GetAddOnMetadata`, which
  both games document), `TuppenceDB.kinds[game]` and a market's `g`.
  - `kinds[game]` is `i` (item number to class * 1000 + sub-class), `c`
    (class to name) and `s` (class * 1000 + sub-class to name), by game
    because the two games sort items differently. `kindOf` saves an
    answer as it gets one, and a finished scan calls `Data.cats()` so
    every priced item has been asked. Nothing is asked at login. The
    export puts `classId` and `subClassId` on each item and lists the
    realm's `categories` with their names. A name the game doesn't give
    is saved as nothing, never as the window's "Category 7".
  - `g` is item to when a quick scan looked for it and found no buyout
    price. It goes when the item is found again; a whole scan replaces
    the market's entry, `g` with it. The export's `gone` rows.
- `filterVersion` (1) says which filters an export can hold. It goes up
  when a kind, a field, an op or an `at` value is added, so the app can
  tell a filter it doesn't know from a broken one. How the filters work,
  with the typed words, is written once for both sides in
  `mods/classic/data/tuppence_filters.md`: change the addon's filters and
  that page, the schema and `filter_of` change with them.
- The fields added after the first export aren't `required` in the
  schema, so an export made before them still passes.
- `mods/classic/data/tuppence_filter_cases.json` is the contract as data,
  asked for by the app session so both test suites read one file: a data
  set of 14 items as an export, 86 typed cases and 104 row cases.
  `mods/classic/tools/tuppence_filter_cases.py` writes it by running the
  real addon in the tests' fake game (it loads `MOCK` from
  `tests/tuppence/run_tests.py`, whose scenarios now run only when that
  file is the program), typing into the search box and reading the rows
  off the window. `tests/tools/test_tuppence_filter_cases.py` fails when
  the file isn't what the addon gives, so **after any change to filters,
  sorting or the typed words, run the tool and commit the file**. Eight
  of its row cases were also worked out by hand in that test. Nine
  breakages of the addon's filters all changed the file.
- What the cases showed that the page had wrong or left out: a bare
  `cloth` is two category filters (two sub-classes have that name), so
  typing "Linen Cloth" and pressing Enter leaves "Linen" as the search
  and adds both; and the search box drops quote marks before matching.
- One export has one price for an item and a house. A history comes from
  taking exports over time; `(game, realm, house, id, suffix, at)` names a
  reading, so the same one twice adds nothing. Two scans between two
  `/reload`s leave only the second.
- An item missing from a house was not on sale at that house's
  `scannedAt`, unless a `gone` row gives a later time.
- A new field can be added without a new version (readers are told to
  ignore what they don't know). Taking one away, or changing what one
  means, is version 2.
- Run on the player's own Forever file (12 Dec 2026): 62,860 prices,
  38,853 items, 8.9 MB, under a second, and it passed the schema in the
  `jsonschema` package's 2020-12 validator. The tests check with a small
  validator of their own, so they need nothing but `lupa`. 70 of 71
  deliberate breakages of the script were caught; the 71st (dropping the
  float-to-whole-number step) changes nothing, because `lupa` already
  gives whole numbers. All 35 breakages of 0.4.1's saving were caught.
- Not asked for yet, and told to the app session as possible: a count of
  lots and of quantity by time left for each item on Classic Era, and a
  deeper scan of the watch list on Forever (`SendSearchQuery`, 100 a
  minute).

## The ledger and the earlier prices (0.5.0)

The app session asked for the player's own sales and purchases, as the
one honest sign of what sells. The player was asked "Should Tuppence start
logging your own auction sales and purchases for the app?" and said "Yes,
build it" (12 Dec 2026). Told to them beforehand: a row when an auction
sells, runs out or is cancelled and when they buy one, no character
names, nothing new on screen. Reading it from the mail was my call.

- Neither game tells an addon that an auction sold. The auction house's
  letters do, and both games read them with the same calls
  (`GetInboxHeaderInfo`, `GetInboxInvoiceInfo`, `GetInboxItemLink`, from
  Blizzard's MailFrame.lua in both branches). `Ledger.read` runs on
  `MAIL_INBOX_UPDATE`, only while the game says a mailbox is open
  (`PlayerInteractionType.MailInfo`, or `MailFrame` shown).
- A sale or a purchase is a letter with an invoice of type `seller` or
  `buyer` (`seller_temp_invoice`, the "sale pending" note, is passed
  over). An auction come back is a letter that can't be answered whose
  subject fits the game's own `AUCTION_EXPIRED_MAIL_SUBJECT` or
  `AUCTION_REMOVED_MAIL_SUBJECT`. Those two are text the game gives
  addons, and a search of public code finds both names in use since the
  first game, but Blizzard's UI source doesn't hold them, so that each
  game has them isn't checked: without them only sales and purchases are
  noted.
- A sale's letter has the item's name only. The row gets an item number
  when exactly one scanned item has that name. A purchase or a returned
  auction has the item in the letter, read from its link.
- The house is `H` or `A` when the sender's name holds the game's word for
  Horde or Alliance. Any other sender (the goblin houses', not yet seen)
  is kept as `who` with no house.
- A row is dated by when the letter was read, with the days it had left.
  The export works out `sentAt` from those, taking a letter to last 30
  days (not checked).
- Telling a letter already noted from a new one: `TuppenceCharDB.mail`
  (per character; the addon's first per-character data) has, for each
  thing a letter can say, when each such letter in the inbox runs out.
  More letters saying it than at the last look are new. A letter's money
  and item are left out of what it says, because the player takes them.
  An inbox with nothing in it changes nothing and sets `emptied`: it may
  not have been filled yet. After that a letter is an old one only if it
  runs out within an hour of when an old one did.
- What that misses: the same sale twice within the hour with the inbox
  emptied between, and letters past the 50 the inbox shows that say the
  same as ones already counted. A mail addon that empties the inbox
  before `MAIL_INBOX_UPDATE` reaches Tuppence would hide letters too.
- A realm keeps its newest 5,000 rows. `seq` never goes back, so
  `(game, realm, n)` names a row for good.
- The export's `ledger` is at the top level, one list for all realms.
  `--lists-only` keeps it.
- Earlier prices: the first time a quick scan changes an item the whole
  scan priced (a price with no time in `t`), `finishQuick` copies that
  price and count to the market's `w` and `wq`. A whole scan replaces
  the entry, so they go. The export's `earlier` rows, dated with the
  house's `scannedAt`. The app session asked for this so its history has
  no holes after a quick scan.
- The app keys a reading by `(game, realm, house, id, suffix, at)` and
  relies on an `earlier` row never sharing that with a price row. The
  addon can't make such a pair (a price a quick scan replaced has a later
  time in `t`, or is gone), but a damaged saved file could, so the export
  script leaves such an earlier row out, and one of two for one item.

## A macro's tooltip (0.5.1)

Found by the session that fixed the same thing in Shipshape, Plunder and
Storied; the player said yes to passing it on (12 Dec 2026). A macro on a
bar that shows an item got no prices.

- That tooltip is a kind of its own, `Enum.TooltipDataType.Macro`, so the
  post call for `Item` never runs for it. `onMacroData` is a second post
  call: `data.lines[1].tooltipType` is 0 for an item and `tooltipID` is
  its number (see the repository's CLAUDE.md for where those names come
  from). It hands `addPrices` the number and whatever link `GetItem`
  gives, so a suffix is used if the tooltip has one.
- `addPrices` adds the lines once for a tooltip, so a game whose item
  script also runs for such a macro gets them once.
- With debug on, a macro's tooltip that gave no item says what it held:
  "a macro's tooltip with no item (kind 1, number 6074)".

## The shopping page (0.6.0)

The player asked for "a shopping-list AH page" like another auction
addon's, said "Search and buy" when asked what they do on it, was shown a
sketch and said "Yes, build it" (12 Dec 2026). Agreed: a page over the
auction window opened from a tab after the game's own, named lists whose
lines are words or one exact item, favourites, the watch list and groups
as ready-made lists, results beside the other houses' saved prices, a
click for an item's lots, and Buy with one question per purchase. My
calls, told beforehand: buyout only, no limits on a line (level, price,
category), searches save prices as a quick scan does, and Tuppence's own
layout and wording. Nothing of the other addon was read.

- The page (`TuppenceShopping`) is a child of the auction window, 100
  frame levels up, with an opaque background, so nothing of Blizzard's
  window is moved or hidden. A second small frame beside the portrait
  holds the search box. Where both sit (`INSETS`) is a guess for each
  game. Forever's taller window gets 17 rows and 21 at the left; Classic
  Era's 12 and 14.
- The tab (`TuppenceShoppingTab`) is made from the game's tab template
  under `pcall`: `CharacterFrameTabButtonTemplate` on Classic Era (what
  `AuctionTabTemplate` inherits), `AuctionHouseFrameTabTemplate` then
  `PanelTabButtonTemplate` on Forever (the first is the base of
  `AuctionHouseFrameDisplayModeTabTemplate`, in Blizzard_AuctionHouseTab.xml,
  and inherits the second). That template has `parentArray="Tabs"`, so our
  tab joins `AuctionHouseFrame.Tabs` by itself, and another addon's tab
  made later goes after it. It goes after the last of
  `AuctionFrameTab1..N` or `AuctionHouseFrame.Tabs`, 3 units on for
  Forever: its XML says -15, but `PanelTemplates_AnchorTabs` moves the
  game's tabs to 3 as the window loads (0.6.0 to 0.7.3 used -15 and
  covered the end of Auctions: a screenshot, 12 Dec 2026). On Classic Era
  it is -8 and nothing moves them. The window's own tab count is not
  touched. With no template the button is a plain one left of Quick scan.
- Opening the page draws the game's picked tab as not picked
  (`PanelTemplates_DeselectTab`) and ours as picked. A click on any of
  the game's tabs shuts the page (`HookScript` on each) and picks that
  tab again by hand, because Forever's `SetDisplayMode` does nothing for
  the mode it is already in.
- A search is a quick scan with `opts.quiet`: `startScan({ { k = "shop",
  label, lines } }, opts)`. `opts` also carries `progress`, `done`,
  `stopped`, `lots` (keep every lot read, with its page and whether it
  is the player's) and `peek` (read one page only and save nothing). A
  quiet scan says nothing in chat but a changed watched price; the page's
  status line has the rest. `startScan` returns `false` and a reason
  instead of talking when it is quiet.
- Results are the items the search was sent for, the items a words line
  found (`scan.byWords`), and a line for each words search that found
  nothing. A words line is a search for part of a name in both games.
- Lots on Classic Era are a quiet quick scan of that one item with
  `opts.lots`, so reading them saves its price. Lots on Forever come from
  `C_AuctionHouse.SendSearchQuery(itemKey, sorts, false)` (sorts: buyout
  then bid, as Blizzard's buy page) and `ITEM_SEARCH_RESULTS_UPDATED`, or
  for goods `SendSearchQuery` and `COMMODITY_SEARCH_RESULTS_UPDATED`;
  more are asked for with `RequestMoreItemSearchResults` /
  `RequestMoreCommoditySearchResults` until the game says it has all.
  **Forever's lots save nothing to the price data**: only the result's
  line on the page is brought up to date (`freshen`). The item key is the
  one the browse result gave (`scan.keys`), so its item level is the
  house's own.
- Buying on Classic Era: `PlaceAuctionBid("list", index, buyout)`, where
  the index must be in the page of results the game holds now. `held`
  looks there for a lot of the same item, size and buyout that isn't the
  player's. If it isn't there, a `peek` scan fetches the page the lot was
  read on and looks again; not found means "That lot has gone." and the
  lots are read again. It is looked for once more when Buy is pressed on
  the question. The game gives no answer to a bid, so chat says "buyout
  sent" and the lots are read again.
- Buying on Forever: an item is `PlaceBid(auctionID, buyout)` and waits
  for `AUCTION_HOUSE_PURCHASE_COMPLETED` (with that auction's number) or
  `AUCTION_HOUSE_SHOW_ERROR`. Goods are `StartCommoditiesPurchase(item,
  n)`, then the house's `COMMODITY_PRICE_UPDATED(unit, total)` fills the
  question, and Buy there is `ConfirmCommoditiesPurchase(item, n)`,
  answered by `COMMODITY_PURCHASE_SUCCEEDED` or `_FAILED`. No, Escape,
  another line or leaving the lots calls `CancelCommoditiesPurchase`. Ten
  seconds without an answer ends the wait.
- Every purchase is sent from a click on Tuppence's own button
  (`TuppenceBuy`'s Buy), never from a timer or an event. The tests' fake
  game refuses a purchase outside a click.
- A lot is left out when it is the player's (`owner` on Classic Era,
  `containsOwnerItem` or `containsAccountItem` on Forever) or has no
  buyout; the note under the lots says how many.
- **A purchase is sent before anything on screen changes** (`purchase`).
  On Forever `StartCommoditiesPurchase` and `PlaceBid` need a click
  (`HasRestrictions` in the documentation), and the game stops counting
  the click once the clicked button is switched off or hidden. 0.6.0 to
  0.7.4 greyed Buy out and shut the question first, and the player got
  ADDON_ACTION_BLOCKED for "UNKNOWN()" from `StartCommoditiesPurchase`
  (12 Dec 2026). That the order is the cause comes from two other
  Forever addons' public bug reports (chsko/better-ah 120,
  hastecraft/super-tweaks 150), not from Blizzard. The tests' fake game
  has the rule (`spendClick`). `ADDON_ACTION_BLOCKED` comes while the
  blocked call runs, so `purchase` knows at once and the page says it.
- Shift-clicked links (0.8.0): both games' windows call
  `ChatFrameUtil.InsertLink`. `ChatEdit_InsertLink` is a copy made as the
  game loads, so hooking that name, as 0.6.0 did, hears nothing. An item
  goes onto the picked list while the box under it has the cursor;
  otherwise its name goes into the page's search box, as the game does
  with its own, unless `ChatFrameUtil.GetActiveWindow()` says chat is
  open. The other way, `linkClick` puts the item of a shift-clicked row
  of ours into chat.
- `Shop.EVENTS` (Forever's ten and `ADDON_ACTION_BLOCKED`) are registered on the main event frame
  under `pcall`; `Shop.event` ignores them unless the page asked.
- The block is one `do ... end` after the price window's; `Shop` is the
  only name outside it (`showMenu` and `askName` were lifted out of the
  price window's block for it).

## Recipe lists (0.9.0)

The player asked to "support a recipe list, which pulls all needed mats
into one group". Shown three versions, they picked the shopping list with
amounts, and "Bags and bank" for what to leave out (12 Dec 2026). My
calls: the button's place and words, - and + stopping at one, what was
bought counting until a mailbox is opened.

- A recipe list is an entry of `TuppenceDB.shop` with `recipes`:
  `{ name, n = times, mats = { { i =, n = } } }` (40 at most). Its `lines`
  stay empty. `list.recipes ~= nil` is the test for one everywhere. A
  recipe is known by its name, as the game writes it.
- The button (`Shop.ensureRecipeButtons`) is made on `TRADE_SKILL_SHOW` or
  `CRAFT_SHOW`, at once and again a moment later, since the game loads its
  window on the same event. Classic Era: `TradeSkillFrame` and, for
  enchanting, `CraftFrame`, each with its own calls (`GetTradeSkill...`,
  `GetCraft...`). Forever: `ProfessionsFrame.CraftingPage`, whose
  `SchematicForm:GetRecipeInfo()` is the recipe picked, and
  `C_TradeSkillUI.GetRecipeSchematic(recipeID, false)` for its slots. Only
  `required` slots count, and the first reagent of each.
- `needs` adds the recipes up; `leftToBuy` takes off
  `GetItemCount(item, true)` (bags and bank; `C_Item` first) and `mailed`.
  It is worked out as it is drawn, so - and + change the numbers at once.
- `mailed` is what was bought since a mailbox was last open: it is in the
  mail, where the game's count doesn't see it, and without it a second
  search would buy it all again. It is forgotten at `/reload`. Classic Era
  gives no answer to a buyout, so there it counts what was sent.
- A material the player has enough of isn't searched for. It is still
  listed, with `enough`, "-" and 0 to buy.
- The website doesn't read `shop`, so nothing changes there.

## Prices for other addons (0.10.0)

The player asked whether Mastercraft could use Tuppence's prices, was told
how, and said "1, and can we add 2 as a setting toggle in tuppence"
(13 Dec 2026): 1 is a public way to ask for a price, 2 the stand-in for
Auctionator.

- `TuppenceAPI` (`VERSION` 1, `GetPrice(item, house)`, `OnScan(fn)`) is
  public: other people's addons may rest on it, so nothing in it changes
  meaning or goes. The comment above its block in `Tuppence.lua` is its
  documentation. It is made as the file loads; prices come at
  `PLAYER_LOGIN`.
- **The stand-in is the one exception to "every global starts with the
  addon's name"**, and the player asked for it: with `TuppenceDB.standIn`
  on, `Auctionator` is a small table of Tuppence's own with the few calls
  other addons make to it. It is off until ticked, never made when there is
  an `Auctionator` already, and has `isTuppence = true`. Auctionator's code
  was not read: the names, arguments and answers are those that Mastercraft
  2.4.2, ForeverFishing and KillDex use when they call it.
- Mastercraft asks for it at `PLAYER_LOGIN`, and its events reach it before
  ours (it loads first), so `Share.put` runs at our `ADDON_LOADED`.
- `GetAuctionPriceByItemID` and `...ByItemLink` give the price at the house
  of the player's side; the `...Age...` pair gives whole days.
  `RegisterForDBUpdate` hears of a whole scan of that house only, because
  Mastercraft takes it for "everything was read just now" and stops
  reminding the player to scan. It reads prices again every minute anyway.
- `CreateShoppingList` becomes a recipe list with one entry, "Missing
  materials" (`Shop.receive`). What is sent is what is still missing, while
  a recipe list takes off what the player has, so that is added first. An
  error from it tells Mastercraft that there is no list.
- Checked outside the tests: Mastercraft's own price and list code, run in
  the fake game against the stand-in, gave the price, "Auctionator (3d
  old)", the refresh after a scan and the right amounts to buy.

## Recent searches (0.11.0)

The player asked to "have a tab or 'recent searches'" on the shopping
page, was shown a sketch and said "Yes, build it" (21 Dec 2026). My calls,
told beforehand: two tabs above the list at the left, 20 searches, a repeat
moves to the top, kept for the account, the page opens on the tab used last.

- `TuppenceDB.recent` is a list of words, newest first, each once (case
  aside, as last typed). `Shop.cleanRecent` mends it on load.
  `TuppenceDB.shopTab` is `"lists"` or `"recent"`. Neither the export nor
  the website reads them.
- Only a search typed into the search box (or a shift-clicked item's name
  put there) is kept, and only once it has started: a list, a line of one
  or a search the house was too busy for isn't.
- The Recent tab hides the "Add to the picked list" box. Right-click gives
  "Add to <list>" for each shopping list (not recipe lists), "Add to a new
  list..." and "Forget this one"; Clear recent asks nothing.
- The tabs are two `UIPanelButtonTemplate` buttons, 83 wide, the picked one
  held lit (`LockHighlight`). The list starts 34 down instead of 8, with two
  rows fewer (12 on Classic Era, 19 on Forever), so it ends higher than
  before. How the tabs look is not seen in game.
- 44 of 45 breakages were caught. The 45th takes `e.dim` out of
  `sideClick`'s first check; the grey line can't be clicked anyway, since
  its row is switched off, as a heading's is.

## Sending prices to the website (0.7.0)

The app session passed on the owner's words, "tell the addon session to add
a setting for exporting the data /w website link". The owner was shown
three versions and picked "Link, steps, Save now" (12 Dec 2026).

- An addon can't send a file or open a web page, so the settings page has
  the site's addresses in boxes to copy from, the steps, and Save now,
  which reloads (`C_UI.Reload`, else `ReloadUI`) so the game writes the
  saved file. It doesn't while a scan runs: the scan would be lost.
  `/tuppence export` says the same in chat.
- Since 0.7.2 the steps are scan, save, upload `Tuppence.lua`: the site's
  Imports page reads the game's own file, so players need no script. The
  script's JSON is still taken. The page and the command name the file's
  folder for the game in use (`savedPath`, a function because `game` is
  only set at login) and say that the small `Tuppence.lua` in a
  character's own folder has no prices.
- The site is a shared pool behind a sign-in the owner runs, while the
  addon is public. Its `/docs/` pages need no sign-in (`/docs/`,
  `importing/`, `export-file/`, `on-sale-now/`, checked 12 Dec 2026), so
  since 0.7.1 the links are `/docs/` and `/docs/importing/`, and the bare
  address is marked as the place to upload that asks you to sign in. The
  other two pages are linked from `/docs/`.
- The site refuses a file timed over 15 minutes ahead of its clock. The
  addon's times are `time()`, the player's own computer clock.
- The site's page on filter words is `/docs/filters/` (public, filter
  version 1). Since 0.7.3 `/tuppence help filters`, a bare `/tuppence
  filter` and the settings page name it. `net`, `age` and `fresh` are the
  site's own words: the addon takes them for a name search.

## Seen in game

- Forever, 10 Dec 2026 (a screenshot of 0.1.0): the button read "Scan
  (Horde)" above the auction window's top right corner, a scan finished, and
  an item's tooltip had a Horde and a Shared line.
- The same screenshot: the tooltip of "Recipe: Elixir of the Sages" (on sale
  for 17g 39s 99c) had the elixir's price, 59s 89c. Blizzard's `GetItem` on
  Forever returns the link in the tooltip's data
  (`TooltipUtil.GetDisplayedItem`). That this link is the made item's while
  the data's `id` is the recipe's is inferred, not seen with debug on. Since
  0.1.1 a link for another item than `id` is left alone, and with debug on
  the tooltip line names both numbers.
- Forever, 11 Dec 2026 (a screenshot of 0.2.0 or 0.3.0): Mageweave Cloth's
  tooltip ended with "Horde  4s 50c  x6,930  (just now)", so a scan's
  quantities reach the tooltip there. The player then asked for "just the
  price" (12 Dec 2026), so 0.3.2 took the count off the tooltip. Quantities
  are still saved and still filter the window.

- Forever, 12 Dec 2026 (a screenshot of the tab row, 0.7.0 installed): the
  Shopping tab is made from the game's template and looks picked while the
  page is open, and Mastercraft's own tab sits after it.

## Not seen in game yet

`/tuppence debug` prints the auctioneer, its faction, the map number, the
zone and what Tuppence made of them when an auction window opens.

- Nothing of 0.11.0: how the Lists and Recent tabs look above the list at
  the left, whether the picked one is plain to see, and whether the list
  and the box under it still fit.
- Nothing of 0.10.0: that Mastercraft shows its Auctionator switch and the
  prices after a `/reload`, whether any addon is upset by an `Auctionator`
  with so little in it, and how the settings page looks with its boxes
  closer together (46 apart, where they were 56). With debug on, chat
  names each addon the first time it asks.
- Nothing of 0.9.0: where the button sits above each profession window
  and whether another addon's window hides it, whether the count of the
  bank is right away from the bank, and how the "To buy" column and the
  - and + look.
- Nothing of 0.7.0: how the settings page looks with the new section
  (worked out to end 526 down a window some 569 high), whether a click in
  an address box leaves the address picked (a mouse click may move the
  cursor after `OnEditFocusGained`), and that Save now reloads in both
  games.
- Nothing of 0.6.0, the shopping page. `/tuppence debug` says which tab
  template was used, the auction window's size and where the page was
  put, and every call sent and event heard. To learn: where the page and
  the search box sit in each game and whether they cover what they
  should; whether the Shopping tab lands on another addon's tab; whether
  purchases go through since 0.8.0 (all were blocked on Forever before); whether
  `PanelTemplates_SelectTab` on Blizzard's tabs upsets the window;
  whether Forever's `SendSearchQuery` wants the browse result's item key
  as is; whether `ITEM_SEARCH_RESULTS_UPDATED` comes for an item with no
  lots; and shift-clicking both ways. If a game refuses purchases, the plan told to the player is
  to open the game's own buy page for the item instead.
- Nothing of 0.5.1: that a macro's tooltip data has those two fields in
  each game, and whether Classic Era's `OnTooltipSetItem` already ran for
  such a macro (then the fix matters on Forever only).
- Nothing of 0.5.0. With debug on, a mailbox prints "mail: N auction
  letters, M new" and a line for each new one. To learn from it: whether
  the invoice types are `seller` and `buyer` in both games, whether the
  two subject names exist, what the sender is called at each house,
  whether `MAIL_INBOX_UPDATE` comes with an empty inbox before the
  letters, whether the days left are a fraction, and whether a Forever
  letter for many of one item gives the count.

- That `UnitFactionGroup("npc")` names an auctioneer's faction, and gives
  nothing for a goblin. The map and the names are there in case it doesn't.
- That the whole-house search is allowed about once in 15 minutes on
  Classic Era (from memory, not from Blizzard's code), and that the game
  takes another search once it has answered one.
- Forever's map numbers (none are listed), whether its goblin houses share
  one market as Classic Era's do, whether `minPrice` leaves out bid-only
  auctions, and whether an item key's `itemSuffix` is the suffix in a link.
- Where the Scan button sits on Classic Era (on Forever it is seen: just
  above the auction window's top right corner).
- A recipe's tooltip on Classic Era. It has no `TooltipDataProcessor`, so
  the lines come from `OnTooltipSetItem` with `GetItem`'s link and no item
  number to check it against. Whether that link is the recipe's, and
  whether the script runs twice for a recipe (which would put the lines in
  the middle of the tooltip), isn't known.
- `GetRealmName()` is blank on Forever (Hopscotch found that), so all of
  Forever's prices are under the key `forever|`.
- The minimap button: its icon (`INV_Misc_Coin_06`, which I take to be the
  copper coins), and whether 150 degrees is clear of the game's own buttons
  in each game. On Classic Era the tracking icon sits near there when the
  player is tracking something.
- Nothing of 0.4.1: that `C_AddOns.GetAddOnMetadata` gives the version,
  that the category names come with `GetItemInfoInstant`, and how long a
  scan's end takes when it asks for the category of some 39,000 item
  numbers at once (the first scan after a login; the quick scan's menu
  already does the same asking).
- Nothing of 0.4.0. What a quick scan rests on, none of it tried:
  that a search with no results still answers (Forever's window shows
  "no results" from `HasFullBrowseResults`, so an event must come; if
  not, the scan stops after 30 seconds with nothing saved, and debug says
  which search it was on); that the category filter with no `subClassID`
  gives the whole category; that Classic Era's exact search takes a plain
  item name; how fast either game takes one search after another; and
  where the Quick scan button sits (100 wide, left of the Scan button).
- Nothing of 0.3.3: that the window is smooth with the player's 42,005
  items, and how long opening it takes there.
- Nothing of 0.3.1: how the coin pictures look in the tooltip, the window
  and chat, and whether the wider columns hold a large price.
- Little of 0.2.0 has been seen in game (only the tooltip's quantity): how the left list, the chips, the
  menu and the two forms look, whether the menu's click-catcher sits right
  above the window, the star and circle textures (the raid markers), and
  whether `GetItemInfoInstant` answers for an item the game hasn't loaded
  (an item without a category is in no category, and a later look at the
  window doesn't ask again until `/reload`).

## Saved data

`TuppenceDB.realms["<era or forever>|<realm>"]` holds `names` (item to
quality digit + name) and one entry per scanned market: `at`, `n` (lots
seen), `p` (item to copper for one) and, since 0.2.0, `q` (item to how many
on sale). An item is its number, or `"number:suffix"` for a random suffix.
A scan collects into its own table and replaces the market's entry only
when it finishes. Since 0.4.0 an entry can also have `t` (item to when a
quick scan read it) and `qat` (when a quick scan last ran), and `at` is 0
for a market that has only had quick scans. Since 0.4.1 it can have `g`,
and the account has `addon` and `kinds`: see "The export for other
programs". Since 0.5.0 it can have `w` and `wq`, a realm can have
`ledger` and `seq`, and `TuppenceCharDB` holds `mail` and `emptied`: see
"The ledger and the earlier prices".

For the whole account, not by realm (`v = 2`): `fav` and `watch` (item to
`true`), `groups` (a list of `{ name, items }`), `sets` (a list of
`{ name, filters }`), `window.filters` and, since 0.6.0, `shop`: a list
of `{ name, lines }` where a line is `{ w = "words" }` or `{ i = item }`
(60 lines at most; `Shop.clean` mends an odd shape on load). Since 0.9.0
one with `recipes` is a recipe list. `standIn` (since 0.10.0) is the
Auctionator setting. `recent` and `shopTab` (since 0.11.0) are the Recent tab's. The export
doesn't write `shop` yet. Loading 0.1's data turns its
`window.both` tick box into the "two houses or more" filter.

## Tests

`mods/classic/tests/tuppence/run_tests.py` has a fake auction house for
each game (`forever()` switches). 76 deliberate breakages of 0.1.0's code
were all caught, 105 of 0.2.0's, 29 of the minimap button's, 18 of
0.3.1's, 42 of 0.3.3's and 108 of the quick scan's, with 17 more of the
whole scan as 0.4.0 rewrote it, 102 of 0.5.0's (with 35 of its part
of the export script), 21 of the macro tooltip's (`hoverMacro`) and 54 of
the shopping page's (42 scenarios). The mock has an inbox: `mail(letters)` opens the
mailbox with them, made by `soldMail`, `wonMail` and `backMail`. The fake houses answer a search by name
(`lotMatches`: part of a name, or all of it) and by category. The mock
counts sorts (`sorts`, `itemSorts`) and `many(n)` seeds a long list. The mock's `plain()` reads each coin picture back as its letter,
so the scenarios still say "4s 20c".

For the shopping page the mock has the buying calls of both games (a
purchase outside a widget's `Click` fails the scenario), the auction
window's tabs with `PanelTemplates_*`, edit boxes that know whether they
have the cursor, and `hooksecurefunc` with both link calls (`shiftClick`
is the game's own use of them). `shopFor(words)`
searches from the page, `lotsOf(name)` clicks a result and waits, and
`shopRows()`, `shopSide()`, `shopStatus()`, `shopNote()`, `buyText()` and
`asking()` read the page back. `openProfession(name, recipes, window)`
opens a fake profession window ("craft" for enchanting), `addRecipe`
picks a recipe, presses the button and picks from its menu, `bags` and
`bank` are what the player has, and `toBuy()` reads that column. 50
breakages of the recipe lists were all caught, and 48 of 49 of the
prices for other addons (the 49th takes out a check for a hidden house
name, which the mock's secret value can't show).

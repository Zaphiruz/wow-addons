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

## Not seen in game yet (all of it, as of 0.1.0)

`/tuppence debug` prints the auctioneer, its faction, the map number, the
zone and what Tuppence made of them when an auction window opens.

- That `UnitFactionGroup("npc")` names an auctioneer's faction, and gives
  nothing for a goblin. The map and the names are there in case it doesn't.
- That the whole-house search is allowed about once in 15 minutes on
  Classic Era (from memory, not from Blizzard's code), and that the game
  takes another search once it has answered one.
- Forever's map numbers (none are listed), whether its goblin houses share
  one market as Classic Era's do, whether `minPrice` leaves out bid-only
  auctions, and whether an item key's `itemSuffix` is the suffix in a link.
- Where the Scan button sits: just above the auction window's top right
  corner, in both games.
- `GetRealmName()` is blank on Forever (Hopscotch found that), so all of
  Forever's prices are under the key `forever|`.

## Saved data

`TuppenceDB.realms["<era or forever>|<realm>"]` holds `names` (item to
quality digit + name) and one entry per scanned market: `at`, `n` (lots
seen) and `p` (item to copper for one). An item is its number, or
`"number:suffix"` for a random suffix. A scan collects into its own table
and replaces the market's entry only when it finishes.

## Tests

`mods/classic/tests/tuppence/run_tests.py` has a fake auction house for
each game (`forever()` switches). 76 deliberate breakages of 0.1.0's code
were all caught.

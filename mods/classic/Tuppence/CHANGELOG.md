# Tuppence changelog

## 0.11.0 (2026-12-21)

- The Shopping tab has two tabs at its left: Lists, as before, and Recent, with your last 20 searches from the search box, newest first.
- Click a recent search to run it again. Right-click it to put it on one of your shopping lists or a new one, or to forget it. Clear recent empties the tab.
- The page opens on whichever of the two tabs you used last.
- The list at the left shows two fewer lines to make room for the tabs: turn the mouse wheel for the rest.

## 0.10.0 (2026-12-13)

- Addons that only know Auctionator's prices, such as Mastercraft, can use Tuppence's. Tick "Answer for Auctionator" on Tuppence's page in Options > AddOns, then `/reload`. It is off until you tick it, and it does nothing while Auctionator itself is installed.
- Those addons will still call the prices Auctionator's. They get your own side's auction house, not the goblin one, and only the lowest price, not how many are on sale.
- With that on, Mastercraft's "Fill an Auctionator shopping list" button makes a recipe list on Tuppence's Shopping tab, with the amounts you still need.
- For addon authors: `TuppenceAPI.GetPrice(item, house)` gives a price and when it was read, and `TuppenceAPI.OnScan(function)` tells you when a scan is done.

## 0.9.0 (2026-12-12)

- Recipe lists. Pick a recipe in your profession window, press Add to Tuppence above it, and choose a list. Enchanting works too.
- On the Shopping tab, a recipe list adds up the materials for everything on it and leaves out what is in your bags and bank. "Search the list" looks for all the rest in one go, with a "To buy" column and about what it will cost.
- The - and + beside a recipe set how many times you want to make it. Right-click a recipe to take it off.
- Click a material to buy it. On Forever, "How many" starts at the number you still need.
- What you buy counts as yours at once, until you next open a mailbox (after that it is counted from your bags).

## 0.8.0 (2026-12-12)

- Buying from the shopping page on Forever: the game was blocking every purchase ("tried to call the protected function"), because the Buy button greyed out, or the question closed, a moment before the purchase was sent. It is now sent first. If the game does block one, the page says so at once.
- Shift-click a row of the price window, a result or a lot on the shopping page, or an item on a shopping list, to link that item in chat.
- Shift-clicking an item in your bags or in chat now reaches the shopping page, which it never did before. With the cursor in the box under a list, the item goes onto that list. Otherwise its name goes into the page's search box, unless you are typing in chat.

## 0.7.4 (2026-12-12)

- Forever: the Shopping tab on the auction window no longer covers the end of the Auctions tab. It is spaced as the game's own tabs are.

## 0.7.3 (2026-12-12)

- The website has a page on the words you can filter with, with examples: https://tuppence.wispy-nook.casa/docs/filters/ (no sign-in). `/tuppence help filters` and `/tuppence filter` with nothing after it now name it, and Tuppence's page in Options > AddOns has the address to copy.
- Three words on that page, `net`, `age` and `fresh`, work on the website only. The page marks them.

## 0.7.2 (2026-12-12)

- Sending your prices to the website no longer needs a script: the website now takes the game's own `Tuppence.lua`. Scan, press "Save now" (or type `/reload`), then sign in and upload that file on the Imports page.
- Tuppence's page in Options > AddOns and `/tuppence export` say where the file is, and that the small `Tuppence.lua` in a character's own folder isn't the one.

## 0.7.1 (2026-12-12)

- The website links on Tuppence's page in Options > AddOns, and in `/tuppence export`, now go to pages anyone can open: what the website is, and the steps in full. The address to upload at is still there, marked as the one that asks you to sign in.

## 0.7.0 (2026-12-12)

- Send your prices to the website. Tuppence's page in Options > AddOns now has the website's address to copy (https://tuppence.wispy-nook.casa, which asks you to sign in), the four steps from a scan to an upload, and a "Save now" button that reloads the game's windows so the game writes Tuppence's file.
- The game doesn't let an addon send anything itself, so the file still goes through the export script on your computer. The page also has the address of the full instructions.
- `/tuppence export` says the same in chat.

## 0.6.0 (2026-12-12)

- A shopping page on the auction window. A "Shopping" tab after the game's own tabs opens it, and so does `/tuppence shop`. It lies over the auction window and shuts when you pick one of the game's tabs.
- Shopping lists: make as many as you like and give each a name. A line is some words ("fine thread") or one exact item. Type words in the box under the list, or click in that box and shift-click an item. A right-click on a row of the price window puts that item on a list too, and `/tuppence shop Name` with a shift-clicked item does it from chat. A list holds 60 lines.
- Your favourites, your watch list and your groups are on the page as ready-made lists.
- "Search the list" looks for every line of the list you picked. A click on one line looks for that line only. The box at the top looks for whatever you type, once.
- Each result shows how many are on sale and the lowest buyout at this house, beside the prices you saved at the other two houses (grey when they are old). A search saves what it finds, as a quick scan does.
- Click a result to see its lots, cheapest first, with lots of the same size and price on one line. Your own lots and lots with no buyout are left out, and the page says how many.
- Pick a line and press Buy. Every purchase asks once, with the price, before any gold moves. It is always a buyout, never a bid.
- On Classic Era a click buys one whole lot, and Tuppence checks the lot is still there before it asks. On Forever, goods sold by the piece have a "How many" box and the house gives the full price before you say yes.
- With `/tuppence debug` on, the page says in chat what it sends to the auction house and what comes back.

## 0.5.1 (2026-12-12)

- A macro on your bars that shows an item (a food or trinket macro, say) now has Tuppence's prices in its tooltip, as the item itself does.

## 0.5.0 (2026-12-12)

- Tuppence now keeps a record of your own auctions: each one that sold, each one you won, and each that ran out or that you cancelled. It reads them from the auction house's letters when you open a mailbox, so open one before you empty it with another addon. No player names are kept.
- The record isn't shown in game yet: it goes into the export for other programs. `/tuppence status` says how many it has.
- A quick scan no longer loses what the last whole scan read: the earlier price is kept beside the new one for the export.
- With `/tuppence debug` on, opening a mailbox says how many auction letters it found and what each new one was.

## 0.4.1 (2026-12-12)

- Nothing changes in the game. Tuppence now saves a little more for programs that read its saved file, such as a price history kept outside the game.
- The game's category of each item (Trade Goods, Herb...) is saved after a scan, or when the price window is opened.
- When a quick scan looks for an item and finds none on sale, the time is saved. A whole scan of that house clears those notes.
- The addon's version is saved with the prices.

## 0.4.0 (2026-12-12)

- A quick scan: read only some prices instead of the whole auction house. A "Quick scan" button beside the Scan button opens a menu of your watch list, your favourites, your groups and the game's categories. Pick one and only those prices are read, which takes seconds for a short list.
- Typed, it is `/tuppence scan watch`, `/tuppence scan fav`, `/tuppence scan` and a group's name, or `/tuppence scan` and a category such as `herb` or `armor/cloth`.
- Everything a quick scan didn't read keeps the price it had. An item it looked for and didn't find is taken off that house's list, as no longer on sale.
- A price read by a quick scan has its own age on the tooltip, and turns grey in its own time. `/tuppence status` and the minimap button say when a house was last read in part.
- After a quick scan the watch list's report tells only of the items it read.
- An item whose name the game hasn't loaded yet is skipped, and chat says how many were. It keeps its price; try again a moment later.

## 0.3.3 (2026-12-12)

- The price window no longer makes the game stutter when a big auction house has been scanned. It used to go through every item again on each click, and twice a second while item names were still loading. Now it keeps its list and only redraws the rows you can see.
- Opening the window can still take a moment with tens of thousands of items: after a scan, or once it has been shut for a minute.
- Items with the same price or spread are listed by item number.

## 0.3.2 (2026-12-12)

- The tooltip shows the price alone: the number on sale is gone from it. Quantities are still counted, and you can still filter on them in the price window.

## 0.3.1 (2026-12-11)

- Prices are written with the game's coin symbols, as the auction house writes them, in tooltips, the price window, filters and the watch list's report. Filters are still typed with letters: price<5s.
- Tuppence's lines on an item's tooltip come under a blank line and a "Tuppence" heading, so they stand apart from other addons' lines.
- The price window is a little wider, to make room for the coins.

## 0.3.0 (2026-12-11)

- A minimap button: left-click opens or closes the price window, right-click opens the settings, and its tooltip says when each auction house was last scanned. Drag it to move it round the minimap.
- The settings page has a "Show the minimap button" box to hide it or bring it back. /tuppence minimap does the same.

## 0.2.0 (2026-12-11)

- The price window has a list on its left: Everything, Favourites, Watch list, your own groups, and the game's categories for what you have scanned. Click one to see only that. Ctrl-click adds another, and Shift-click shows everything but that one.
- Filters: the "+ Filter" button adds a quality, a house the item must have a price at, a price range, a spread in coin or in percent, or a quantity on sale. Price and quantity can be for one house, any house, or (quantity only) all houses added up.
- Each filter in use shows as a chip above the list. Click a chip to turn it round ("not Herb"), or its x to take it off. "Clear all" takes them all off.
- Filters can be typed too. Type them in the search box and press Enter: `qty<500 spread>25% -herb` lists items with fewer than 500 on sale and a spread over 25%, leaving out herbs. `/tuppence help filters` lists the words, and `/tuppence filter` takes the same ones.
- The old tick box for "priced at two houses or more" is now a chip that is on to start with.
- Favourites and a watch list: click the star or the circle at the left of a row, or right-click the row. After a scan, chat says which watched items changed price at that house, from what to what, and which are no longer on sale.
- Your own groups: right-click a row to put the item in a group or start a new one, then pick the group in the list on the left. `/tuppence group`, `ungroup` and `groups` do the same from chat.
- The Saved button keeps the filters in use under a name and brings them back later. They are kept for your whole account.
- Scans now count how many of each item are on sale. Tooltip lines show it: Horde 4s 20c x501 (2 hours ago). A house scanned before this version has no amounts until it is scanned again, and until then a quantity filter leaves its items out.
- On Classic Era the game has no Herb or Cloth sub-categories under Trade Goods, so `-herb` works there only once you make a group called Herb. On Forever the game has them.

## 0.1.1 (2026-12-10)

- A recipe's tooltip now shows the recipe's own price. On Forever it showed the price of the thing the recipe makes.

## 0.1.0 (2026-12-07)

- First version, for Classic Era and World of Warcraft: Forever.
- A Scan button on the auction window (and /tuppence scan) reads the price of everything for sale: the lowest buyout for one of each item.
- Three markets are kept apart: the Horde auction house, the Alliance one, and the goblin one both sides share (Booty Bay, Gadgetzan, Everlook). A scan is filed under the house you are standing at, and the button says which. Prices are kept for your whole account, so a Horde and an Alliance character on one realm fill in each other's columns.
- Item tooltips show a line for each house that has a price, with how long ago that house was scanned. A price older than three days is grey; the number of days can be changed.
- /tuppence opens a window listing every scanned item with its price at each house and the spread between the cheapest and the dearest, in coin and percent. Type in the search box to find an item, click a heading to sort, and untick the box to see items priced at only one house.
- If Tuppence gets a place wrong, /tuppence market horde, alliance or shared sets it right, and it is remembered for that place.
- Items with a random suffix ("of the Bear") have a price for each suffix. Auctions with no buyout are left out.
- /tuppence help lists every command. The settings are under Options > AddOns > Tuppence.

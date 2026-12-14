# Pantry changelog

## 0.8.0 (2026-12-13)

- The Food button now uses food with a buff while you aren't Well Fed, and ordinary food once you are, so buff food isn't wasted. With only buff food in your bags it eats that either way. Of several buff foods it picks the one that restores the most health; food that only helps fishing goes last.
- Conjured food and water go first, even when what you bought is stronger. Before, the Water button skipped conjured water when you carried something better.
- Drinks with a buff are used only when you have no other drink.
- The button can't change in a fight: if Well Fed runs out in one, it catches up when the fight ends.
- /pantry debug says which food buff Pantry sees on you.

## 0.7.1 (2026-12-13)

- A merchant who doesn't sell the version for your level no longer sells you an older one in its place. With 30 of 40 Morning Glory Dew in your bags, a merchant whose water stopped at Moonberry Juice sold you 10 of that; now Pantry buys nothing there and fills up where the right one is sold.
- This goes for all water, food, arrows and bullets with "Move up" ticked, even when you have none left. To buy an older version anyway, untick "Move up" on its row.

## 0.7.0 (2026-12-12)

- The "Running low" notice says how many of an item are in your bank: "Sacred Candle 3 of 20  40 in bank". The line in chat says it too. An item with none in the bank reads as before.
- What is in the bank doesn't make an item less low: the notice is about what you carry.
- For a thing that moves up with your level it is the bank's count of the version for your level.
- On World of Warcraft: Forever this is your character's own bank, not the account's.
- /pantry debug says what the game answered for your bags and your bank, for each low item.

## 0.6.0 (2026-12-10)

- The "Running low" notice now stays on screen for as long as you are in a city or an inn, instead of going after ten seconds.
- While it is up it follows your bags: a line goes when you have enough of that item again, the notice goes when nothing is low, and it comes up when something runs low while you are there.
- It goes when you walk out. A click sends it away until you next walk into a city or an inn. The line in chat is still said once, on walking in.
- After a /reload in a city or an inn the notice is up again without a line in chat.
- A new box under "Tell me when I come into town" in Options > AddOns > Pantry, "Keep the notice up while I'm in a city or an inn", is ticked to start with. Untick it and the notice goes after ten seconds as before.
- A town's streets don't count: the game only tells addons about cities and the inside of an inn, the places where you get rested.

## 0.5.0 (2026-12-06)

- Macros for your best consumables: Food, Water, Health potion, Mana potion, Healthstone and Bandage. Tick the ones you want on the new Macros page, under Pantry in Options > AddOns, and Pantry makes each as an ordinary macro in the General tab of the macro window. Drag its picture from that page to an action bar once.
- Each button always uses the best you carry that your level allows: the food or drink that restores the most, the strongest potion, your best healthstone, the best bandage your First Aid can use. Conjured food and water come first when they are as good. The button shows that item's picture and how many you have.
- Food and drink with a buff are never used, and neither are potions that restore both health and mana, or anything for battlegrounds only.
- The game lets no macro change in a fight, so a button catches up when the fight ends. When you run out, the button keeps showing the last one.
- Unticking a box removes its macro. Pantry leaves every other macro alone. The General tab is shared by all your characters, and each one's buttons use what that character carries.
- /pantry debug says what each macro points at.

## 0.4.0 (2026-12-06)

- Moving up with your level is set on each item: things that come in better versions (water, food, arrows, bullets) have a "Move up" box on their row in Pantry's window. Untick it and Pantry keeps buying exactly the one you listed.
- Buying is set on each item too, by the row's Buy button. The two boxes for the whole list, "Buy at merchants" and "Move up with my level", are gone from the window and the settings page. Your list takes over what they were set to: if buying was off, every item is now on Never.
- A new Buy setting, Stock up, for things a merchant only has a few of: Pantry buys all the merchant has, even when you already carry your number. When the merchant never runs out it tops up to your number, as Always does. Your spending limit, the gold you keep and the room in your bags still count.
- The minimap button's tooltip says how many things are on your list and how many are running low.

## 0.3.0 (2026-12-06)

- The bank: each item in Pantry's window has two new boxes. With "From bank" ticked, Pantry takes what you are short of out of your bank when you open it. With "To bank" ticked, it puts away what you carry over your number. Both are off until you tick them.
- One line in chat says what went in and what came out, and another says what it couldn't move and why (full bags, a full bank).
- Hold Shift while you open the bank to skip it that once. /pantry bank does it again while the bank is open.
- Things that move up with your level are fetched as the version for your level.
- On World of Warcraft: Forever this is your character's own bank; the account's bank is left alone.

## 0.2.0 (2026-12-06)

- Pantry has its own window for your list, so your bags can stay open while you fill it: drop an item anywhere on it, type how many to keep, and take one off with the x. /pantry opens and closes it. The list is no longer on the settings page; /pantry settings opens that.
- A minimap button: left-click for the window, right-click for the settings, drag it round the minimap. /pantry minimap or a box on the settings page hides it.
- Water, food, arrows and bullets move up with your level. List Ice Cold Milk, and at level 15 Pantry buys Melon Juice instead, a full stock of it, and says so when you gain the level. Bread stays bread and meat stays meat. A merchant who doesn't sell the best one for your level sells you the best they have. One switch turns this off.
- Each item has its own Buy setting, changed with a click: Always, When low (only once it is low enough for the notice, then filled up), or Never (only watched, for things you make or find).
- The three switches (buying, the notice in town, moving up) are on the window as well as on the settings page.

## 0.1.0 (2026-12-06)

- First version. List the things you want in your bags and how many of each: drop an item on the settings page, or type /pantry add with a shift-clicked item and a number.
- When a merchant window opens, Pantry buys what is short of everything on your list that the merchant sells. Hold Shift while opening the merchant to skip it.
- Two guards on the spending, both off to start with: the most gold to spend at one merchant, and an amount of gold never to go below. Pantry also buys no more than your bags have room for, and says what it left out and why.
- When you walk into an inn or a city with something running low, a small notice on screen and a line in chat name what and how many you have. One setting says how low counts as low; to start with, anything short does.
- Every setting is in Options > AddOns > Pantry. /pantry help lists the commands.

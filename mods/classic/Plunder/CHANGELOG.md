# Plunder changelog

## 0.5.0 (2026-12-13)

- The line on an item's tooltip that says what Plunder would roll now comes under a blank line and the name "Plunder", so you can tell it from what other addons add. The line itself now reads "Would roll Greed (...)", in white.

## 0.4.0 (2026-12-12)

- The loot toasts can have a dark, see-through strip behind each one, so they stay readable over snow, sand or sky. Pick how dark under Toasts in Options > AddOns > Plunder: "Background", from 5% to 100% in steps of 5.
- It starts at None, which is how the toasts looked before.
- Each strip is as wide as its toast's picture and words. Picking a strength shows two sample toasts to see it by.

## 0.3.2 (2026-12-12)

- A macro that shows an item, such as "#showtooltip" with "/use", now gets the "Plunder would roll..." line in its tooltip while you are in a group, the same as the item itself.
- /plunder debug says what it found in a macro's tooltip when you point at one.

## 0.3.1 (2026-12-07)

- Fixed: a finished trade wasn't summed up. Plunder waited for the game to say that both of you had pressed Trade, and on Forever that didn't come. Now it keeps what was in the window each time either of you presses Trade, and sums up the last of those when the trade is complete.
- `/plunder debug` says what was in the trade window at each press of Trade, and why a finished trade wasn't summed up when it isn't.

## 0.3.0 (2026-12-06)

- The toasts have a size: a new Size dropdown on the settings page makes them 75%, 100%, 125%, 150%, 175% or 200% of what they were. Text, pictures and width grow together, and the toasts stay where you put them.
- A new Lines at once dropdown sets how many toasts show before the oldest drops off, from 3 to 10. It was always 6.
- Picking either one shows two sample toasts, so you see the change straight away.

## 0.2.3 (2026-12-06)

- Clams, crates and pouches no longer stay closed because Plunder thinks a mail window is open that isn't. It remembered a window from the moment it opened and, on Forever, wasn't always told it had closed, so nothing was opened until a /reload. Now it asks the game each time whether you are at a vendor, bank, mailbox or auction house, and also looks whether one of those windows is on screen.
- `/plunder debug` says which window is in the way of opening, and how Plunder knows.

## 0.2.2 (2026-12-06)

- Clams and crates no longer stop opening after the first two. Plunder counted its tries by bag slot and never started again, so the third clam to land in the same slot stayed closed until a loading screen. The same happened to a stack: only two of it were opened.
- `/plunder debug` says when a container is left alone because it was used twice and is still there.

## 0.2.1 (2026-12-05)

- A toast for coins is now one line with each coin's own picture: the gold, silver and copper you got, each number followed by its coin. Coins you got none of are left out. The single gold coin beside the line is gone.

## 0.2.0 (2026-12-05)

- A minimap button. Left-click it for one list with a tick for each part of Plunder: fast loot, opening clams and crates, loot toasts, automatic rolls and the trade summary. Click a line to switch that part on or off; the list stays open until you click somewhere else.
- Switching the trade summary back on from the list brings it back the way you had it (whisper, group or printed for you).
- Right-click the button for the settings, hover it to see what is on, drag it around the minimap. Hide it with the "Show the minimap button" box in the settings or `/plunder minimap`.
- Fixed: the blue box for moving the toasts stayed on screen after the settings were closed. It now goes away with the settings page.
- `/plunder move` shows that box without the settings window in the way. Right-click the box, or type `/plunder move` again, when you're done.

## 0.1.0 (2026-12-04)

- Fast loot: when the game's Auto Loot is picking things up, the loot goes to your bags without the loot window opening. The window still appears for anything that needs you: a bind-on-pickup question, full bags, or an item the master looter has to hand out.
- Opens clams, crates, bags and unlocked lockboxes in your bags by itself, out of combat. `/plunder leave` and an item link keeps one kind closed.
- Shows what you loot as short lines on screen, with the item's icon. You can include coin and what your group loots, set the lowest quality shown, and drag the lines where you want them.
- Automatic rolls on group loot, from a list of rules you put in order: the first rule that fits an item decides between Need, Greed, Pass, Disenchant or asking you. For example: ask me about cloth armor, greed on everything else green. It starts switched off, and with a box ticked that keeps it out of raids.
- A single item can have its own roll that beats the list: `/plunder roll`, an item link, and need, greed, pass, de or ask.
- While you are in a group, an item's tooltip says what Plunder would roll on it.
- Sums up a finished trade: what you gave and what you got, whispered to the other player, said to your group, or only shown to you.
- Settings are in Options > AddOns > Plunder, or type `/plunder`. `/plunder help` lists every command.
- Works on Classic Era and World of Warcraft: Forever.

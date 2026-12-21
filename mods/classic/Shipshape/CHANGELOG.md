# Shipshape changelog

## 0.13.0 (2026-12-21)

- An elixir, scroll or buff food isn't asked for while a buff on you already gives as much of the same thing. With Arcane Intellect (+31 Intellect) on you, a Scroll of Intellect (+12) or an Elixir of Wisdom no longer shows; with only rank 1 of it, the scroll still does. Power Word: Fortitude does the same for Stamina scrolls, Inner Fire and Devotion Aura for armor scrolls, Mark of the Wild for every stat, Blessing of Wisdom for Mageblood, and so on.
- An item that gives more than one thing, such as the Elixir of the Mongoose (Agility and critical strike), is only left out when you already have as much of each. One that does something that can't be compared, such as growing bigger, is always shown.
- A buff that is about to run out doesn't count, and a buff someone else cast on you counts as much as your own. Buffs given as a share (Blessing of Kings) don't count.
- On Forever the amount of your Well Fed buff is read from the buff itself, since one Well Fed stands for every level of food.
- /shipshape debug says which item a buff on you matched.

## 0.12.1 (2026-12-13)

- A spell whose damage or healing is done by a hidden spell of the same name now shows the talents that change it. On Forever, Prayer of Mending and Penance said nothing of Twin Disciplines, and Holy Shock, Mutilate and the hunter's traps were missing talents the same way. On Classic Era the same went for Lightning Shield, Holy Nova's healing, Touch of Weakness, Shadowguard and Execute.

## 0.12.0 (2026-12-13)

- A spell's tooltip now says what your talents change on it, above the list of ranks: the talent, the points you have in it and the change, such as "Improved Renew (3/3)" and "+15% healing", or "Mental Agility (5/5)" and "-10% cost". Only talents you have points in are listed, and a spell none of them changes gets nothing.
- A talent's tooltip in the talent window lists the spells it changes and by how much at the points you have. A talent you have no points in shows what one point would do, in grey. A talent that changes many spells names five and counts the rest.
- This first version covers talents that change a number of a spell: its damage or healing, cost, cast time, cooldown, how long it lasts, range, and its chance to crit or hit. Talents that do something when a thing happens, such as a chance to stun, and talents that raise your own strength or health are not listed yet. A few talents the game works out in a hidden way are missing too, among them Improved Arcane Missiles and most totem talents.
- Works on Classic Era and on Forever, each with its own talents.
- A new box under "Your trainer" in Options > AddOns > Shipshape, "Spell and talent tooltips say what your talents change", switches these lines off.
- /shipshape debug says how many of your talents it found and whether the game let it add to talents' tooltips.

## 0.11.0 (2026-12-13)

- The ranks Shipshape lists in a spell's tooltip now come under a blank line and the name "Shipshape", so you can tell them from what other addons add. Shipshape's own icons are as before.

## 0.10.1 (2026-12-12)

- A macro that shows a spell, such as "#showtooltip Wrath" with "/cast Wrath", now lists the spell's ranks in its tooltip, the same as the spell itself. Before, only the spell's own button and the spellbook did.
- /shipshape debug says whether the game let Shipshape add to macros' tooltips, and what it found in one when you point at it.

## 0.10.0 (2026-12-06)

- A spell's tooltip, in the spellbook and on your bars, now lists every rank of the spell with the level it is learned at. The ranks you have say "learned" in green, the one you can buy says "at your trainer now" in gold, and the ranks still to come are grey.
- A rank no trainer sells, such as the first rank of a talent or a rank that drops as a book, says "not from a trainer".
- Only the next rank is ever marked as at your trainer, even when you are high enough for the one after it: the trainer sells them in order.
- A spell without ranks keeps its one line, and so do Shipshape's own buff icons. That line is gold now when the trainer has the spell, to match the list.
- The box under "Your trainer" in Options > AddOns > Shipshape that switched the one line off now switches the list off.

## 0.9.2 (2026-12-06)

- Someone too low level for your buff no longer gets an icon. A buff lands on players up to ten levels under the level its rank is learned at, so the rank 6 Power Word: Fortitude you learn at 60 is offered from level 50. Below that the game only said "Target is too low level".
- The same goes for the group's version: someone too low for your Prayer of Fortitude keeps their icon for the single buff, without the right-click.
- A paladin's next blessing is offered to someone too low for the first one.
- `/shipshape debug` says who was left out for being too low, and for which buff.

## 0.9.1 (2026-12-06)

- The trainer's line on a spell's tooltip no longer has a price: it says the level only, such as "Rank 5 at level 32", or "Rank 5 at your trainer now" once you are high enough.
- The level-up line in chat names what your trainer has new for you without adding up what it costs.

## 0.9.0 (2026-12-06)

- The tooltip of every spell of your class, in the spellbook and on your bars, has a new last line that says when your trainer sells the next rank and for how much. It is grey before you are high enough ("Rank 5 at level 32 (1g 10s)") and green once you are ("Rank 5 at your trainer now (1g 10s)"). For every class, on Classic Era and Forever.
- When you gain a level, one line in chat says what your trainer has new for you and what it costs together, and how many things from earlier levels you still haven't bought.
- Only what a trainer sells is offered: a rank that drops as a book never is, and the later ranks of a talent only once you have the talent. The price is the trainer's full price, before any discount.
- The tooltips of Shipshape's own buff icons have the line too.
- Two new boxes under "Your trainer" in Options > AddOns > Shipshape switch the tooltip line and the level-up line off.
- A buff icon for someone out of range can't be clicked any more. Its tooltip says to come closer, and it works again within a few seconds of them being in range. Before, the click went through and the game answered that they were too far.
- If you keep the window up in a fight, every icon can be clicked during it: the game doesn't let an addon switch them on or off then, so a faint one that is still too far gets the game's own message.

## 0.8.1 (2026-12-06)

- Arcane Intellect is asked for on warriors and rogues too, as Divine Spirit is since 0.8.0. To leave a role out, untick its box beside the buff under Buffs for others.

## 0.8.0 (2026-12-06)

- A buff someone already has from another player now shows as a grey icon on their card. Click it to cast your own over it; right-click casts the group version. Before, the icon went away as soon as anyone had given the buff.
- A person keeps a card while they carry another player's buff that you could give, so with a second buffer of your class in the group the window is up more often.
- The tooltip of a grey icon says who gave the buff and how long it has left.
- New box in Options > AddOns > Shipshape: "Show buffs from other players, greyed out". Untick it and the window works as it did before.
- Divine Spirit is asked for on warriors and rogues too. To leave a role out, untick its box beside the buff under Buffs for others.

## 0.7.0 (2026-12-05)

- The icons on your card are in order of what they are: buffs for yourself, then the group buffs you are missing, then weapon oils and stones, elixirs and flasks, protection potions, scrolls, buff food, and last your own items.
- A slightly wider gap shows where one kind ends and the next begins.

## 0.6.0 (2026-12-05)

- A new look for the window: each person is a dark card with a stripe in their class's color down its left edge, and a small gap before the next card.
- The icons are tidier: the picture's rounded border is trimmed off and each icon has a thin black edge.
- The window has no box around everything any more, so it covers less of the game.

## 0.5.0 (2026-12-05)

- The window is laid out by person now, not by buff: each person's name, in their class's color, with an icon beneath for everything they are missing. Your own block comes first and also holds the items you can use.
- Click an icon to cast that buff on that person. Right-click still casts the group version, such as Prayer of Fortitude.
- An icon for someone out of range is faint. Hover an icon to see who it is for, how many people are missing that buff, and what a click does.
- Icons sit eight to a line, and the window is only as wide and as tall as what is in it.
- The window has a block for up to ten people at a time, and says how many more are waiting.

## 0.4.0 (2026-12-05)

- A search box on every list page in the settings: type part of a name and only the lines with it are left. It is forgotten when you leave the page.
- On the buff pages a class's name finds all of that class's buffs, and what is found keeps its class heading.
- On the food page a food's name finds the group it belongs to.
- While you search, the two buttons read "Tick found" and "Untick found" and only change the lines that were found.

## 0.3.0 (2026-12-05)

- Each buff for others has a box for each role: Tank, Healer and Damage. Untick a role and that buff is no longer asked for on people with it, so Fear Ward can be for tanks only, or Blessing of Might for everyone but healers.
- For paladins, a person a blessing isn't ticked for gets the next blessing that is: Might unticked for healers and Kings ticked gives healers Kings.
- The role is the one the game gives each person. Someone with no role counts as Damage, and in a raid a person marked Main Tank counts as a tank. `/shipshape debug` prints the role it sees for everyone.
- The two buff pages list every class's buffs under a heading for each class, in that class's color, with your own class first. Other classes' buffs are there to see: only your own can be ticked.

## 0.2.0 (2026-12-05)

- Shipshape now knows the consumables itself: weapon oils, sharpening stones and poisons, elixirs and flasks, protection potions, scrolls, and food that leaves a buff. Any of them in your bags gets a row while what it gives isn't on you. You no longer add them one by one.
- Buffs for every class that has them, not only priests: mages, druids, paladins, warlocks, hunters, shamans and warriors.
- Of buffs that replace each other (a mage's armors, a hunter's aspects, a paladin's auras and blessings, a shaman's weapon buffs) you are asked for one: the first that is ticked. Buffs for special moments, such as Dampen Magic, Thorns, the resistance auras or Battle Shout, start unticked.
- Everything comes in categories: buffs for others, buffs for yourself, weapon oils and stones, elixirs and flasks, protection potions, scrolls, buff food, and other items. Each has its own page under Shipshape in Options > AddOns, with a tick for every buff or item and buttons to tick or untick them all.
- Each category has its own boxes for when it is asked for: alone, in a party, in a raid, and only inside a dungeon or raid. Buffs start out everywhere, items only inside a dungeon or raid. These replace the single "Show it" choice, and what you had chosen carries over.
- Food is ticked by what it gives (Stamina, Agility, Intellect, and on Forever also things like critical strike or fishing skill), not food by food. It is asked for while you have no food buff.
- A minimap button: left-click for a list that switches each category on or off, right-click for the settings, drag it around the minimap. `/shipshape minimap` or a box in the settings hides it.
- "Other items" keeps the list you made yourself, for anything Shipshape doesn't know. `/shipshape add` still adds to it.
- The window shows up to 20 rows.

## 0.1.0 (2026-12-04)

- A small window lists the buffs your group is missing, one row each, with who is missing it. It disappears when nobody is missing anything.
- Click a row to cast the buff on the next person who needs it and is in range. Right-click casts the group version, such as Prayer of Fortitude, if you know it.
- A buff that is about to run out counts as missing. You choose how many minutes before, or never.
- Priests come first: Fortitude, Divine Spirit, Shadow Protection and Fear Ward for the group, Inner Fire and Touch of Weakness for yourself. Divine Spirit isn't asked for on warriors and rogues. Other classes follow.
- Items you use yourself can be on the list too, for every class: weapon oil and sharpening stones go on your main hand weapon, elixirs and flasks are drunk. Add one with `/shipshape add` and a shift-clicked item, or from the settings page. A row only shows while you have the item in your bags.
- Each buff and each item can be kept for dungeons and raids only.
- The window itself can show always, only in a group, or only in a dungeon or raid, and hides during a fight unless you say otherwise.
- Hovering a row shows a plain tooltip: what it is, who is missing it and what a click does. There are no menus on the window. Every setting, including moving and sizing it, is in Options > AddOns > Shipshape, which `/shipshape` opens.
- Works on Classic Era and World of Warcraft: Forever.

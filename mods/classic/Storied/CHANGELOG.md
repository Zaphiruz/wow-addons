# Storied changelog

## 0.8.0 (2026-12-13)

- The story Storied adds to an item's or a player's tooltip now comes under a blank line and the name "Storied", so you can tell it from what other addons add.

## 0.7.1 (2026-12-12)

- A macro that shows an item, such as "#showtooltip" with "/use", now gets the item's story in its tooltip, the same as the item itself.
- A macro's tooltip can't tell which enchant is on the item now, so there it shows the last enchant Storied knows of.
- /storied debug says what it found in a macro's tooltip when you point at one.

## 0.7.0 (2026-12-04)

- The thank-you whisper for a resurrect or summon has moved to a new addon, Hattip, which also thanks for buffs and trades and can use an emote. The "Say thanks" box and its two messages are gone from Storied's settings.
- If you used it, install Hattip: the first time it loads it takes over your two messages and whether the whisper was on.
- Storied still remembers who resurrected, summoned or soulstoned you, and shows it on their tooltip.

## 0.6.0 (2026-11-28)

- The debug messages can be switched on in Options > AddOns > Storied, as well as with /storied debug.
- Debug now stays on after a /reload or logging in again, until you switch it off. While it's on, a line at login says so.

## 0.5.0 (2026-11-26)

- If you also have the Hitched addon, your proposals, weddings and divorces are part of your story (`/storied`), and the line at the top says who you're married to.
- New "Marriage" switch in Options > AddOns > Storied to leave them out.
- The settings rows sit a little closer together, to make room for it.

## 0.4.1 (2026-11-22)

- Fixed an error when you asked for the settings during a fight (/storied settings, or the Settings button on the story window). The game doesn't let addons open the settings window in combat, so Storied now tells you and opens it when the fight ends.

## 0.4.0 (2026-11-12)

- Enchants you put on your own gear are now remembered, such as "Lesser Agility by you, 12 Nov 2026". Before, only enchants from a trade were recorded.
- Items you use on your gear, like armor kits and Arcanums, are remembered too, named after the item: "Rugged Armor Kit by you". Use them from your bags; from an action bar they're named after their spell instead.
- When you replace an enchant yourself, the tooltip shows yours instead of losing the line.

## 0.3.0 (2026-11-11)

- Type `/storied` to open your story: a window listing your level-ups and deaths, newest first, with filters for each. `/storied settings` opens the settings.
- Level-ups record where you dinged, your total time played, and how long the level took. Storied asks for /played quietly, so it doesn't fill your chat.
- Deaths record what killed you (and with which spell), where, at what level, and how big your group was. On World of Warcraft: Forever it names the enemy you were fighting.
- Your story starts the first time you log in with this version; earlier levels and deaths can't be recovered.
- New switches for "Level-ups" and "Deaths" in Options > AddOns > Storied.

## 0.2.0 (2026-11-11)

- Players you've grouped with now have a history on their tooltip: where you first and last grouped, and how many times, such as "First grouped: Scholomance, 3 Oct 2026".
- A group counts once when someone joins it, at the dungeon it goes into. A different dungeon with the same group is a new time; running back in after a wipe isn't.
- Their tooltip also says when they resurrected, summoned or soulstoned you, once you accepted it. A soulstone can only be credited when its caster was in your group.
- Optional thank-you whisper when you accept a resurrect or summon. It's off until you switch on "Say thanks" in the settings, where both messages can be edited.
- New switches for "Grouped with" and "Help" in Options > AddOns > Storied.

## 0.1.0 (2026-11-11)

- Remembers the history of your gear and shows it in item tooltips. It records from the day you install it; nothing earlier can be recovered.
- Enchants: who put each enchant on your gear and when, from the "Will not be traded" slot of a trade, such as "Crusader by Bob, 11 Nov 2026". Once an enchant is replaced, the old one isn't shown.
- Where it came from, for green and better gear: the creature and zone it dropped in (and how many were in your group), chests, lockboxes (with who picked the lock), quest rewards, vendors, trades and mail, including auctions you won.
- Weapon kills: your killing blows, counted on the weapon in your hand, or on your bow, gun or wand right after a shot.
- Each part can be switched off in Options > AddOns > Storied, or type `/storied`. "Show on tooltips" hides the lines without stopping the recording.
- History is kept per character, and per kind of item: two copies of the same item share one history.
- Works on Classic Era and World of Warcraft: Forever.

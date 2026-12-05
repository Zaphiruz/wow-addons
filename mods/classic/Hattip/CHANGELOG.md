# Hattip changelog

## 0.1.1 (2026-12-05)

- Fixed: on World of Warcraft: Forever, signing in could send a thank-you aimed at nobody ("You thank everyone around you."). The buffs you already had were taken for new ones. Buffs that are listed while the world loads, or that have already been running for a while, are no longer thanked for.

## 0.1.0 (2026-12-04)

- Says thanks for you when another player buffs you, resurrects you, summons you or gives you something in a trade.
- Each of the four has its own on/off switch, emote and optional whisper. Whispers can use {name} for their name and {buff} for the buff.
- The emote is the game's own, aimed at the player, so they read "Yourname thanks you." They have to be nearby, as when you type /thank and their name.
- Buffs are thanked for when they come from outside your group and last five minutes or more, so shields, heals over time, auras and totems don't count.
- A trade is thanked for when the other player gave you something: an item, gold, an enchant or a picked lock.
- The same player is thanked for buffs, or for trades, at most once every five minutes. You can change the minutes.
- If you used Storied's thank-you whisper, your two messages and its on/off setting are taken over the first time Hattip loads.
- Settings are in Options > AddOns > Hattip, or type `/hattip`. `/hattip test` shows what each kind of thanks would do without sending anything.
- Works on Classic Era and World of Warcraft: Forever. On Forever the game is surest of who buffed you when they are your target, under your mouse or showing a nameplate, so friendly nameplates help.

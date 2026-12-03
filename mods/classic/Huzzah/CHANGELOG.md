# Huzzah changelog

## 0.5.0 (2026-12-03)

- The settings page (Options > AddOns > Huzzah) has a new layout: each kind of level-up has two lines, with more room for your message.
- The emote is picked from a dropdown menu. Before, you clicked a button to step through the emotes one at a time.
- What to say is picked from a dropdown menu too: "My own message", or one of your Hawker lists by name.
- While a Hawker list is picked, your own message is greyed out and can't be typed in. It is still kept as the backup for a list that is empty or gone.
- A picked list that Hawker no longer has is shown in red as missing, and your own message is sent until you pick another.

## 0.4.0 (2026-12-02)

- New, with the Hawker addon (0.5.0 or newer): each kind of level-up can take its message from one of your Hawker lists. Pick the list with the new button in Options > AddOns > Huzzah, and Huzzah sends a random line from it, never the same one twice in a row. Lines can use {name} and {level}.
- Your typed message stays as the backup: it's sent when Hawker isn't installed, or the list was renamed, deleted or is empty.
- `/huzzah test` shows which list a line came from, and `/huzzah debug` says when a list couldn't be used and why.
- Without Hawker, Huzzah works as before.

## 0.3.1 (2026-11-28)

- World of Warcraft: Forever: a guildmate in your group, or one you're looking at, is congratulated once for a level. Before, they could get two messages: the game writes their name one way on the guild list and another way in the world, and Huzzah took them for two players.
- Forever: a player who shares your first name is now cheered like anyone else. Before, Huzzah took them for you and stayed quiet.
- Forever: `{name}` in your messages is always the first name. From the guild list it used to be the full name.
- Forever: a guildmate who is your target gets the real emote even when Huzzah noticed their level on the guild list first.

## 0.3.0 (2026-11-28)

- The debug messages can be switched on in Options > AddOns > Huzzah, as well as with /huzzah debug.
- Debug now stays on after a /reload or logging in again, until you switch it off. While it's on, a line at login says so.

## 0.2.0 (2026-11-28)

- Fixed congratulating someone for levels they gained while they weren't in your group. Someone who leaves and comes back two levels higher is no longer cheered for both: when a player joins your group, Huzzah just notes their level, and only cheers for a level they gain while grouped with you. The same goes for someone who rejoins the guild.
- When you level up, Huzzah now quietly tells the other Huzzah users in your guild and group, so they can cheer for you right away instead of noticing a minute later. Nobody sees this message in chat, and it's sent even when your own "You" line is switched off. Players without Huzzah are noticed the same way as before.
- A congratulation that can't be sent right away (the game blocks addon chat during boss fights) is no longer dropped. Huzzah tries again every 5 seconds, up to three more times.
- `/huzzah debug` now says when someone's level was only noted, when a hidden message was sent or heard, and when a message is waiting to be tried again.

## 0.1.7 (2026-11-22)

- Fixed an error when you typed /huzzah during a fight. The game doesn't let addons open the settings window in combat, so Huzzah now tells you and opens it when the fight ends.

## 0.1.6 (2026-11-13)

- Fixed Huzzah still congratulating you in guild chat after your own level-up on World of Warcraft: Forever. It now finds you on the guild list by your character, not only by name.
- As a backstop, for 30 seconds after your own level-up nobody is congratulated for reaching that same level.
- `/huzzah debug` says how many guild members it could read, and how many the game hid, when it can't find you on the list.

## 0.1.5 (2026-11-12)

- The emote for someone else's level-up now only plays when they're your target. Before, it could cheer at whatever you had targeted, such as an NPC, when a party member dinged.
- On World of Warcraft: Forever, if they aren't your target there's no emote; your chat message still goes out. On Classic Era the emote line naming them is used, as before.

## 0.1.4 (2026-11-12)

- Fixed Huzzah congratulating you in guild chat after your own level-up on World of Warcraft: Forever. Your own ding now only uses the "You" setting.
- `/huzzah debug` now shows how the guild list writes your name, and where each level-up was noticed.

## 0.1.3 (2026-11-12)

- Fixed an "AddOn 'Huzzah' tried to call the protected function" error on World of Warcraft: Forever, where no emote played. Forever blocks emote lines sent by addons, so there Huzzah does the plain emote instead: aimed at the person if they're your target, otherwise just "You cheer." Your party or guild message still names them. Classic Era is unchanged.

## 0.1.2 (2026-11-11)

- Fixed congratulating yourself in guild chat on your own level-up, as if you were a guildmate. Your own ding now only uses the "You" setting.

## 0.1.1 (2026-11-10)

- Emotes now name the person who leveled up, such as "Yourname cheers for Bob!". The game only aims emotes at your target, so if they're your target you do the real emote, and otherwise Huzzah sends an emote line with their name in it.

## 0.1.0 (2026-11-10)

- Cheers someone on when they level up: an emote aimed at them and a message, a moment after the ding.
- Four kinds of level-up, each with its own on/off switch, emote and message: group members (party or raid chat), guildmates (guild chat), strangers nearby (a whisper) and your own (guild chat).
- Messages can use {name} and {level}. Leave the emote as None or the message empty to skip it.
- Settings are in Options > AddOns > Huzzah, or type `/huzzah`. `/huzzah test` shows what each would do without sending anything.
- Group members are seen right away. Guildmates elsewhere are noticed when the guild list refreshes, so that can come a minute or so late. Strangers are only seen while targeted, moused over or showing a nameplate.
- Works on Classic Era and World of Warcraft: Forever.

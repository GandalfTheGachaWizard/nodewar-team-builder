# Changelog

## v1.8.3

**New**
- Awakening Dark Knight and Agent (both specs) now stay on the bench unless an officer picks them (+ / Must play, or placed in Defense). They're never swapped in automatically or suggested as subs or invites, and the Not in the team list marks them "class rule".

**Changed**
- A player's own performance now counts a bit more than their class: the Player stats ↔ Class meta blend is 60/40 instead of 50/50 (a saved 50/50 is moved to 60/40 once; the slider still sets it).

## v1.8.2

**New**
- **📤 Share code** on the Team tab copies the current team as one line for Discord; other officers press **📥 Import** (or Ctrl+V) and their app shows exactly the same team, locked in for that war date, with the same Defense and Flex.
- Put anyone in Defense or take them out by hand: **+ / −** on the Flex & Defense tab (now with the Main platoon next to Flex and Defense), or right-click a player → 🛡 Defense. A player taken out is replaced by the next weakest class, and shared team codes carry the exact Defense.

**Fixed**
- Defense no longer takes key classes to fill its empty slots: a weak player on Berserker Succession or Valkyrie could be sent to Defense. Fillers are now the weakest classes only; Shai, Valkyrie and the rage (BSR) classes stay in the platoon unless nobody else is left.

## v1.8.1

**Fixed**
- Manual signup posts (people apply and wait in **Available** until they're placed) are read correctly: everyone under Available used to be marked "can't" and left out of the team; they now count as signed up. The post's header and colour legend no longer show up as unknown names, and "Can’t" is recognised with either apostrophe.

## v1.8.0

**New**
- **War map** tab: follow the war live. Our kills and deaths appear on the map as the Ikusa log is written, each for 5 minutes (you can change it), fading out so the map never gets cluttered.
- **After the war** on the War map: replay the whole war with a time slider and ▶ Play (1–60×), filter by player or by kills / deaths, and click any kill or death to jump to that moment.
- The War map uses the real Black Desert world map, dimmed so the marks stand out (brightness adjustable). It downloads the first time and then works offline.
- Forts are shown where they really stand for Balenos and Serendia, coloured by who holds them at that moment (us or an enemy), with each fort's capture history on hover. Fort holders need a recent Ikusa version that logs fort captures.
- Team tab: **−** takes a player out of the team, and the new **Not in the team** list shows everyone else with why they aren't in; **+** puts them in.
- **🔒 Lock in** saves the team for the war date, so it stays exactly as you picked it until you unlock it.
- **Last NW** shows when each player was last in the team, counted in node wars (last NW, 3 NWs ago, never).
- Linux download: a single file you can run without installing Python.

**Changed**
- The Team tab fits on one screen: fewer columns (the rest is in the player tooltip), rows sized to fit the whole team, and the buttons at the top of the side card. The old bench list is replaced by the Not in the team list.
